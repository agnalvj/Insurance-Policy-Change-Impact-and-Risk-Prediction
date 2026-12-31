"""Auditor/Manager governance: thresholds, audit logs, analytics, model registry & retraining."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.app.core.database import get_db
from backend.app.core.deps import get_current_user, require_roles
from backend.app.models.entities import (
    ROLE_AUDITOR_MANAGER,
    Amendment,
    AmendmentVersion,
    AuditLog,
    ModelRegistryRecord,
    OutcomeRecord,
    Policy,
    RiskThresholdConfig,
    User,
)
from backend.app.schemas.governance import (
    AnalyticsDashboardResponse,
    AuditLogRead,
    ModelActionRequest,
    ModelRegistryRead,
    RetrainRequest,
    ThresholdConfigRead,
    ThresholdUpdateRequest,
)
from backend.app.services.audit_service import record_audit
from backend.app.services.prediction_service import get_active_threshold_config
from backend.app.services.retraining_service import (
    approve_and_deploy_model,
    assess_retraining_readiness,
    rollback_to_model,
)

router = APIRouter(tags=["governance"])


@router.get("/thresholds", response_model=list[ThresholdConfigRead])
def list_thresholds(
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> list[RiskThresholdConfig]:
    return list(
        db.execute(
            select(RiskThresholdConfig).order_by(RiskThresholdConfig.id.desc())
        ).scalars().all()
    )


@router.post(
    "/thresholds",
    response_model=ThresholdConfigRead,
    status_code=status.HTTP_201_CREATED,
)
def update_thresholds(
    body: ThresholdUpdateRequest,
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles(ROLE_AUDITOR_MANAGER)),
) -> RiskThresholdConfig:
    prev_cfg, prev_low, prev_med = get_active_threshold_config(db)
    if prev_cfg is not None:
        prev_cfg.is_active = False

    new_cfg = RiskThresholdConfig(
        low_max=round(body.low_max, 4),
        medium_max=round(body.medium_max, 4),
        reason=body.reason,
        is_active=True,
        updated_by=actor.id,
    )
    db.add(new_cfg)
    db.flush()

    record_audit(
        db,
        action="RISK_THRESHOLDS_UPDATED",
        entity_type="risk_threshold_config",
        entity_id=new_cfg.id,
        actor=actor,
        before_state={"low_max": prev_low, "medium_max": prev_med},
        after_state={"low_max": new_cfg.low_max, "medium_max": new_cfg.medium_max, "reason": body.reason},
    )
    db.commit()
    db.refresh(new_cfg)
    return new_cfg


@router.get("/audit-logs", response_model=list[AuditLogRead])
def list_audit_logs(
    entity_type: str | None = None,
    limit: int = 100,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(ROLE_AUDITOR_MANAGER)),
) -> list[AuditLog]:
    stmt = select(AuditLog).order_by(AuditLog.created_at.desc(), AuditLog.id.desc()).limit(min(limit, 500))
    if entity_type:
        stmt = stmt.where(AuditLog.entity_type == entity_type)
    return list(db.execute(stmt).scalars().all())


@router.get("/analytics/dashboard", response_model=AnalyticsDashboardResponse)
def analytics_dashboard(
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> AnalyticsDashboardResponse:
    total_policies = int(db.execute(select(func.count(Policy.id))).scalar_one())
    total_amendments = int(db.execute(select(func.count(Amendment.id))).scalar_one())
    total_versions = int(db.execute(select(func.count(AmendmentVersion.id))).scalar_one())
    mandatory_fails = int(
        db.execute(
            select(func.count(Amendment.id)).where(Amendment.has_mandatory_failure.is_(True))
        ).scalar_one()
    )

    by_wf = dict(
        db.execute(select(Amendment.workflow_status, func.count(Amendment.id)).group_by(Amendment.workflow_status)).all()
    )
    by_tier = dict(
        db.execute(
            select(Amendment.latest_risk_tier, func.count(Amendment.id))
            .where(Amendment.latest_risk_tier.is_not(None))
            .group_by(Amendment.latest_risk_tier)
        ).all()
    )
    by_cat = dict(
        db.execute(
            select(Amendment.amendment_category, func.count(Amendment.id)).group_by(Amendment.amendment_category)
        ).all()
    )
    by_out = dict(
        db.execute(
            select(OutcomeRecord.outcome_status, func.count(OutcomeRecord.id)).group_by(OutcomeRecord.outcome_status)
        ).all()
    )

    active_model = db.execute(
        select(ModelRegistryRecord).where(ModelRegistryRecord.status == "ACTIVE")
    ).scalar_one_or_none()
    _, low_max, med_max = get_active_threshold_config(db)

    return AnalyticsDashboardResponse(
        total_policies=total_policies,
        total_amendments=total_amendments,
        total_versions=total_versions,
        by_workflow_status={str(k): int(v) for k, v in by_wf.items()},
        by_risk_tier={str(k): int(v) for k, v in by_tier.items()},
        by_amendment_category={str(k): int(v) for k, v in by_cat.items()},
        outcome_status_counts={str(k): int(v) for k, v in by_out.items()},
        mandatory_failure_count=mandatory_fails,
        active_model_version=active_model.model_version if active_model else None,
        active_thresholds={"low_max": low_max, "medium_max": med_max},
    )


@router.get("/models", response_model=list[ModelRegistryRead])
def list_models(
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> list[ModelRegistryRecord]:
    return list(
        db.execute(select(ModelRegistryRecord).order_by(ModelRegistryRecord.id.desc())).scalars().all()
    )


@router.get("/models/{model_version}/metrics", response_model=ModelRegistryRead)
def get_model_metrics(
    model_version: str,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(ROLE_AUDITOR_MANAGER)),
) -> ModelRegistryRecord:
    rec = db.execute(
        select(ModelRegistryRecord).where(ModelRegistryRecord.model_version == model_version)
    ).scalar_one_or_none()
    if rec is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Model version not found.")
    return rec


@router.post("/models/retrain")
def trigger_retraining_check(
    body: RetrainRequest,
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles(ROLE_AUDITOR_MANAGER)),
) -> dict:
    return assess_retraining_readiness(db, actor=actor, reason=body.reason)


@router.post("/models/{model_version}/approve-deploy", response_model=ModelRegistryRead)
def approve_deploy(
    model_version: str,
    body: ModelActionRequest,
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles(ROLE_AUDITOR_MANAGER)),
) -> ModelRegistryRecord:
    return approve_and_deploy_model(db, model_version=model_version, actor=actor, reason=body.reason)


@router.post("/models/{model_version}/rollback", response_model=ModelRegistryRead)
def rollback(
    model_version: str,
    body: ModelActionRequest,
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles(ROLE_AUDITOR_MANAGER)),
) -> ModelRegistryRecord:
    return rollback_to_model(db, model_version=model_version, actor=actor, reason=body.reason)
