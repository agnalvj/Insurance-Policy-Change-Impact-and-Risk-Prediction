"""Amendment lifecycle, immutable versioning, preliminary/final assessments & diffs."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.app.core.config import get_settings
from backend.app.models.entities import (
    Amendment,
    AmendmentDocument,
    AmendmentVersion,
    OutcomeRecord,
    Policy,
    RiskAssessment,
    RuleEvaluation,
    User,
)
from backend.app.schemas.amendment import (
    AmendmentPayload,
    FieldDiff,
    PreliminaryAssessResponse,
    RiskAssessmentRead,
    RuleEvaluationRead,
    VersionCompareResponse,
)
from backend.app.services.audit_service import record_audit
from backend.app.services.prediction_service import run_ml_prediction
from backend.app.services.recommendation_engine import generate_recommendations_and_route
from backend.app.services.rules_engine import evaluate_rules


def _policy_prior_amendment_context(
    db: Session, policy_id: int, effective_date, *, exclude_amendment_id: int | None = None
) -> tuple[int, float]:
    stmt = select(AmendmentVersion).join(Amendment).where(Amendment.policy_id == policy_id)
    if exclude_amendment_id is not None:
        stmt = stmt.where(Amendment.id != exclude_amendment_id)
    versions = db.execute(stmt).scalars().all()
    if not versions:
        return 0, -1.0
    prior_dates = [v.amendment_effective_date for v in versions if v.amendment_effective_date <= effective_date]
    if not prior_dates:
        return len(versions), -1.0
    last_date = max(prior_dates)
    return len(versions), float((effective_date - last_date).days)


def serialize_assessment(ra: RiskAssessment) -> RiskAssessmentRead:
    return RiskAssessmentRead(
        assessment_stage=ra.assessment_stage,
        risk_probability=ra.risk_probability,
        risk_probability_pct=ra.risk_probability_pct,
        risk_tier=ra.risk_tier,
        risk_increasing_factors=ra.shap_increasing,
        risk_decreasing_factors=ra.shap_decreasing,
        explanation_disclaimer=ra.explanation_disclaimer,
        recommendations=ra.recommendations,
        thresholds_used=ra.thresholds_used,
        model_version=ra.model_version,
        predicted_at=ra.predicted_at,
    )


def run_preliminary_assessment(
    db: Session, policy: Policy, payload: AmendmentPayload
) -> PreliminaryAssessResponse:
    """Run non-persisted preliminary ML risk assessment + rule check during data entry."""
    prior_count, days_since = _policy_prior_amendment_context(
        db, policy.id, payload.amendment_effective_date
    )
    rule_out = evaluate_rules(policy, payload)
    pred, _ = run_ml_prediction(
        db,
        policy,
        payload,
        version_number=1,
        prior_amendment_count=prior_count,
        days_since_last_amendment=days_since,
    )
    actions, projected_status = generate_recommendations_and_route(pred, rule_out)

    assessment = RiskAssessmentRead(
        assessment_stage="PRELIMINARY",
        risk_probability=pred["risk_probability"],
        risk_probability_pct=pred["risk_probability_pct"],
        risk_tier=pred["risk_tier"],
        risk_increasing_factors=pred["risk_increasing_factors"],
        risk_decreasing_factors=pred["risk_decreasing_factors"],
        explanation_disclaimer=pred["explanation_disclaimer"],
        recommendations=actions,
        thresholds_used=pred["thresholds_used"],
        model_version=pred["model_version"],
        predicted_at=datetime.fromisoformat(pred["predicted_at"]),
    )
    rules_read = [
        RuleEvaluationRead(
            rule_code=r.rule_code,
            rule_name=r.rule_name,
            severity=r.severity,
            passed=r.passed,
            message=r.message,
            details=r.details,
        )
        for r in rule_out.evaluations
    ]
    return PreliminaryAssessResponse(
        assessment=assessment,
        rule_evaluations=rules_read,
        has_mandatory_failure=rule_out.has_mandatory_failure,
        projected_workflow_status=projected_status,
    )


def _persist_version_evaluations_and_assessment(
    db: Session,
    *,
    amendment: Amendment,
    version: AmendmentVersion,
    policy: Policy,
    payload: AmendmentPayload,
    prior_count: int,
    days_since: float,
    docs_count: int,
) -> tuple[RiskAssessment, str, bool]:
    rule_out = evaluate_rules(policy, payload, docs_uploaded_count=docs_count)
    for r in rule_out.evaluations:
        db.add(
            RuleEvaluation(
                amendment_version_id=version.id,
                rule_code=r.rule_code,
                rule_name=r.rule_name,
                severity=r.severity,
                passed=r.passed,
                message=r.message,
                details=r.details,
            )
        )

    pred, threshold_cfg_id = run_ml_prediction(
        db,
        policy,
        payload,
        version_number=version.version_number,
        prior_amendment_count=prior_count,
        days_since_last_amendment=days_since,
        docs_uploaded_count=docs_count,
    )
    actions, workflow_status = generate_recommendations_and_route(pred, rule_out)

    ra = RiskAssessment(
        amendment_version_id=version.id,
        assessment_stage="FINAL",
        risk_probability=pred["risk_probability"],
        risk_probability_pct=pred["risk_probability_pct"],
        risk_tier=pred["risk_tier"],
        shap_increasing=pred["risk_increasing_factors"],
        shap_decreasing=pred["risk_decreasing_factors"],
        explanation_disclaimer=pred["explanation_disclaimer"],
        recommendations=actions,
        thresholds_used=pred["thresholds_used"],
        threshold_config_id=threshold_cfg_id,
        model_version=pred["model_version"],
        predicted_at=datetime.fromisoformat(pred["predicted_at"]),
    )
    db.add(ra)
    db.flush()

    version.workflow_status_at_submission = workflow_status
    amendment.workflow_status = workflow_status
    amendment.current_version_number = version.version_number
    amendment.latest_risk_tier = ra.risk_tier
    amendment.latest_risk_probability = ra.risk_probability
    amendment.has_mandatory_failure = rule_out.has_mandatory_failure
    amendment.amendment_category = payload.amendment_category
    amendment.amendment_subtype = payload.amendment_subtype
    return ra, workflow_status, rule_out.has_mandatory_failure


def create_amendment(
    db: Session,
    *,
    policy: Policy,
    payload: AmendmentPayload,
    change_summary: str | None,
    actor: User,
) -> Amendment:
    """Submit a new amendment (creates Version 1 + OutcomeRecord + rules + FINAL ML assessment)."""
    settings = get_settings()
    prior_count, days_since = _policy_prior_amendment_context(
        db, policy.id, payload.amendment_effective_date
    )
    amd_code = f"AMD-{uuid.uuid4().hex[:8].upper()}"

    amendment = Amendment(
        amendment_code=amd_code,
        policy_id=policy.id,
        amendment_category=payload.amendment_category,
        amendment_subtype=payload.amendment_subtype,
        current_version_number=1,
        workflow_status="PENDING_EVAL",
        created_by=actor.id,
    )
    db.add(amendment)
    db.flush()

    version = AmendmentVersion(
        amendment_id=amendment.id,
        version_number=1,
        amendment_effective_date=payload.amendment_effective_date,
        payload_snapshot=payload.model_dump(mode="json"),
        change_summary=change_summary or "Initial submission",
        workflow_status_at_submission="PENDING_EVAL",
        submitted_by=actor.id,
    )
    db.add(version)
    db.flush()

    ra, wf_status, has_fail = _persist_version_evaluations_and_assessment(
        db,
        amendment=amendment,
        version=version,
        policy=policy,
        payload=payload,
        prior_count=prior_count,
        days_since=days_since,
        docs_count=payload.docs_uploaded_count,
    )

    # Create PENDING outcome record honoring configurable reporting lag (never coerced to 0)
    lag = int(settings.OUTCOME_REPORTING_LAG_DAYS)
    obs_end = policy.policy_expiry_date + timedelta(days=lag)
    db.add(
        OutcomeRecord(
            amendment_id=amendment.id,
            amendment_effective_date=payload.amendment_effective_date,
            policy_expiry_date=policy.policy_expiry_date,
            reporting_lag_days=lag,
            observation_end_date=obs_end,
            outcome_status="PENDING",
            adverse_outcome=None,
            claim_dispute_flag=None,
            amendment_rejection_reversal_flag=None,
            material_admin_inconsistency_flag=None,
            is_late_reported=False,
        )
    )

    record_audit(
        db,
        action="AMENDMENT_SUBMITTED",
        entity_type="amendment",
        entity_id=amendment.id,
        actor=actor,
        after_state={
            "amendment_code": amd_code,
            "version_number": 1,
            "workflow_status": wf_status,
            "risk_probability_pct": ra.risk_probability_pct,
            "risk_tier": ra.risk_tier,
            "has_mandatory_failure": has_fail,
            "model_version": ra.model_version,
        },
    )
    db.commit()
    db.refresh(amendment)
    return amendment


def create_amendment_version(
    db: Session,
    *,
    amendment: Amendment,
    policy: Policy,
    payload: AmendmentPayload,
    change_summary: str,
    actor: User,
) -> AmendmentVersion:
    """Append an immutable new version (correction/resubmission), preserving all prior history."""
    next_ver = int(amendment.current_version_number) + 1
    prior_count, days_since = _policy_prior_amendment_context(
        db, policy.id, payload.amendment_effective_date
    )

    version = AmendmentVersion(
        amendment_id=amendment.id,
        version_number=next_ver,
        amendment_effective_date=payload.amendment_effective_date,
        payload_snapshot=payload.model_dump(mode="json"),
        change_summary=change_summary,
        workflow_status_at_submission="PENDING_EVAL",
        submitted_by=actor.id,
    )
    db.add(version)
    db.flush()

    uploaded_doc_count = db.execute(
        select(func.count(AmendmentDocument.id))
        .join(AmendmentVersion)
        .where(AmendmentVersion.amendment_id == amendment.id)
    ).scalar_one()
    eff_docs = max(int(payload.docs_uploaded_count), int(uploaded_doc_count))

    before_status = amendment.workflow_status
    ra, wf_status, has_fail = _persist_version_evaluations_and_assessment(
        db,
        amendment=amendment,
        version=version,
        policy=policy,
        payload=payload,
        prior_count=prior_count,
        days_since=days_since,
        docs_count=eff_docs,
    )

    record_audit(
        db,
        action="AMENDMENT_VERSION_SUBMITTED",
        entity_type="amendment",
        entity_id=amendment.id,
        actor=actor,
        before_state={"version_number": next_ver - 1, "workflow_status": before_status},
        after_state={
            "version_number": next_ver,
            "workflow_status": wf_status,
            "risk_probability_pct": ra.risk_probability_pct,
            "risk_tier": ra.risk_tier,
            "has_mandatory_failure": has_fail,
            "model_version": ra.model_version,
            "change_summary": change_summary,
        },
    )
    db.commit()
    db.refresh(version)
    return version


def compare_amendment_versions(
    db: Session, amendment: Amendment, v_from: int, v_to: int
) -> VersionCompareResponse:
    ver_a = db.execute(
        select(AmendmentVersion).where(
            AmendmentVersion.amendment_id == amendment.id,
            AmendmentVersion.version_number == v_from,
        )
    ).scalar_one_or_none()
    ver_b = db.execute(
        select(AmendmentVersion).where(
            AmendmentVersion.amendment_id == amendment.id,
            AmendmentVersion.version_number == v_to,
        )
    ).scalar_one_or_none()
    if ver_a is None or ver_b is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Requested version(s) {v_from} / {v_to} not found for amendment {amendment.id}.",
        )

    all_keys = sorted(set(ver_a.payload_snapshot.keys()) | set(ver_b.payload_snapshot.keys()))
    diffs: list[FieldDiff] = []
    for k in all_keys:
        va = ver_a.payload_snapshot.get(k)
        vb = ver_b.payload_snapshot.get(k)
        if va != vb:
            diffs.append(FieldDiff(field=k, from_value=va, to_value=vb))

    def _latest_ra(ver_id: int) -> RiskAssessment | None:
        return db.execute(
            select(RiskAssessment)
            .where(RiskAssessment.amendment_version_id == ver_id)
            .order_by(RiskAssessment.id.desc())
            .limit(1)
        ).scalar_one_or_none()

    def _mand_fails(ver_id: int) -> int:
        return int(
            db.execute(
                select(func.count(RuleEvaluation.id)).where(
                    RuleEvaluation.amendment_version_id == ver_id,
                    RuleEvaluation.severity == "MANDATORY",
                    RuleEvaluation.passed.is_(False),
                )
            ).scalar_one()
        )

    ra_a = _latest_ra(ver_a.id)
    ra_b = _latest_ra(ver_b.id)
    return VersionCompareResponse(
        amendment_id=amendment.id,
        from_version=v_from,
        to_version=v_to,
        payload_diffs=diffs,
        from_risk_probability_pct=ra_a.risk_probability_pct if ra_a else None,
        to_risk_probability_pct=ra_b.risk_probability_pct if ra_b else None,
        from_risk_tier=ra_a.risk_tier if ra_a else None,
        to_risk_tier=ra_b.risk_tier if ra_b else None,
        from_model_version=ra_a.model_version if ra_a else None,
        to_model_version=ra_b.model_version if ra_b else None,
        from_mandatory_failures=_mand_fails(ver_a.id),
        to_mandatory_failures=_mand_fails(ver_b.id),
    )
