"""Non-additive policy-level risk aggregation and trend calculation."""

from __future__ import annotations

import math

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.models.entities import Amendment, AmendmentVersion, Policy, RiskAssessment
from backend.app.schemas.policy import PolicyRiskSummary, RiskTrendPoint
from backend.app.services.prediction_service import get_active_threshold_config
from backend.ml.registry.model_registry import classify_risk_tier


def compute_policy_risk_summary(db: Session, policy: Policy) -> PolicyRiskSummary:
    """Compute bounded policy-level risk using Noisy-OR (never simple addition) + max + trend."""
    _, low_max, med_max = get_active_threshold_config(db)

    amendments = db.execute(
        select(Amendment)
        .where(Amendment.policy_id == policy.id)
        .order_by(Amendment.created_at.asc(), Amendment.id.asc())
    ).scalars().all()

    probs: list[float] = []
    trend: list[RiskTrendPoint] = []

    for amd in amendments:
        # Take the latest version's FINAL assessment (fallback to latest PRELIMINARY if none)
        latest_version = db.execute(
            select(AmendmentVersion)
            .where(AmendmentVersion.amendment_id == amd.id)
            .order_by(AmendmentVersion.version_number.desc())
            .limit(1)
        ).scalar_one_or_none()
        if latest_version is None:
            continue

        assessment = db.execute(
            select(RiskAssessment)
            .where(
                RiskAssessment.amendment_version_id == latest_version.id,
                RiskAssessment.assessment_stage == "FINAL",
            )
            .order_by(RiskAssessment.id.desc())
            .limit(1)
        ).scalar_one_or_none()
        if assessment is None:
            continue

        p = float(min(max(assessment.risk_probability, 0.0), 1.0))
        probs.append(p)
        trend.append(
            RiskTrendPoint(
                amendment_id=amd.id,
                amendment_code=amd.amendment_code,
                version_number=latest_version.version_number,
                amendment_category=amd.amendment_category,
                amendment_effective_date=latest_version.amendment_effective_date,
                risk_probability=round(p, 5),
                risk_probability_pct=round(p * 100.0, 2),
                risk_tier=assessment.risk_tier,
                model_version=assessment.model_version,
            )
        )

    trend.sort(key=lambda t: (t.amendment_effective_date, t.amendment_id))

    if probs:
        # Noisy-OR independence heuristic: 1 - prod(1 - p_i), strictly bounded in [0, 1]
        log_complement = sum(math.log(max(1.0 - p, 1e-12)) for p in probs)
        noisy_or = round(1.0 - math.exp(log_complement), 5)
        max_p = round(max(probs), 5)
        latest_p = trend[-1].risk_probability
        tier = classify_risk_tier(noisy_or, low_max, med_max)
    else:
        noisy_or = 0.0
        max_p = 0.0
        latest_p = None
        tier = "LOW"

    return PolicyRiskSummary(
        policy_id=policy.id,
        policy_number=policy.policy_number,
        amendment_count=len(probs),
        noisy_or_risk_probability=noisy_or,
        noisy_or_risk_pct=round(noisy_or * 100.0, 2),
        max_amendment_risk_probability=max_p,
        max_amendment_risk_pct=round(max_p * 100.0, 2),
        latest_amendment_risk_probability=latest_p,
        policy_risk_tier=tier,
        aggregation_note=(
            "Policy-level combined risk uses non-additive Noisy-OR (1 - Π(1 - p_i)) "
            "assuming conditional independence across amendments, shown alongside max "
            "amendment risk and chronological trend."
        ),
        trend=trend,
    )
