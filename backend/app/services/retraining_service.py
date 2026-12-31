"""Controlled model retraining, Auditor approval gate, and rollback service.

NEVER automatically retrains or deploys when a new outcome is recorded.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.models.entities import ModelRegistryRecord, OutcomeRecord, User
from backend.app.services.audit_service import record_audit
from backend.ml.registry.model_registry import load_registry_index
from backend.ml.registry import model_registry as ml_reg


def _save_registry_index(index: dict[str, Any]) -> None:
    ml_reg._save_registry_index(index)


def assess_retraining_readiness(db: Session, actor: User, reason: str) -> dict[str, Any]:
    """Check matured outcome counts and report retraining readiness (no auto-deployment)."""
    outcomes = db.execute(select(OutcomeRecord)).scalars().all()
    matured = [o for o in outcomes if o.outcome_status in ("ADVERSE", "NO_ADVERSE")]
    pending = [o for o in outcomes if o.outcome_status == "PENDING"]
    adverse = [o for o in matured if o.outcome_status == "ADVERSE"]

    active_rec = db.execute(
        select(ModelRegistryRecord).where(ModelRegistryRecord.status == "ACTIVE")
    ).scalar_one_or_none()

    min_required = 200
    ready = len(matured) >= min_required
    summary = {
        "retraining_mode": "CONTROLLED_MANUAL_APPROVAL_REQUIRED",
        "auto_deployed": False,
        "ready_for_candidate_training": ready,
        "minimum_matured_outcomes_required": min_required,
        "matured_db_outcomes": len(matured),
        "pending_excluded_outcomes": len(pending),
        "matured_adverse_outcomes": len(adverse),
        "active_model_version": active_rec.model_version if active_rec else None,
        "reason": reason,
        "message": (
            "Sufficient matured outcomes collected. Trigger offline candidate pipeline `backend.ml.training.train_models`, "
            "register candidate, then approve via POST /api/v1/models/{version}/approve-deploy."
            if ready
            else f"Database holds {len(matured)} matured outcomes ({len(pending)} PENDING excluded). Minimum {min_required} matured outcomes required before training a new candidate; active model remains unchanged."
        ),
    }
    record_audit(
        db,
        action="MODEL_RETRAIN_REQUESTED",
        entity_type="model_registry",
        entity_id=active_rec.model_version if active_rec else "NONE",
        actor=actor,
        after_state=summary,
    )
    db.commit()
    return summary


def approve_and_deploy_model(
    db: Session,
    *,
    model_version: str,
    actor: User,
    reason: str,
) -> ModelRegistryRecord:
    """Promote an eligible CANDIDATE/ARCHIVED model to ACTIVE while preserving previous active."""
    target = db.execute(
        select(ModelRegistryRecord).where(ModelRegistryRecord.model_version == model_version)
    ).scalar_one_or_none()
    if target is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Model version '{model_version}' not found in registry.",
        )

    prev_active = db.execute(
        select(ModelRegistryRecord).where(ModelRegistryRecord.status == "ACTIVE")
    ).scalar_one_or_none()
    prev_version = prev_active.model_version if prev_active else None

    if prev_active and prev_active.id != target.id:
        prev_active.status = "ARCHIVED"

    target.status = "ACTIVE"
    target.approved_by = actor.id
    target.approved_at = datetime.now(timezone.utc)

    # Mirror active pointer in filesystem registry_index.json if present
    index = load_registry_index()
    if model_version in index.get("models", {}):
        for v_key, entry in index["models"].items():
            if entry.get("status") == "ACTIVE":
                entry["status"] = "ARCHIVED"
        index["models"][model_version]["status"] = "ACTIVE"
        index["active_version"] = model_version
        _save_registry_index(index)

    record_audit(
        db,
        action="MODEL_APPROVED_AND_DEPLOYED",
        entity_type="model_registry",
        entity_id=model_version,
        actor=actor,
        before_state={"active_version": prev_version},
        after_state={"active_version": model_version, "reason": reason},
    )
    db.commit()
    db.refresh(target)
    return target


def rollback_to_model(
    db: Session,
    *,
    model_version: str,
    actor: User,
    reason: str,
) -> ModelRegistryRecord:
    """Roll back active model to a preserved ARCHIVED version with audit logging."""
    target = db.execute(
        select(ModelRegistryRecord).where(ModelRegistryRecord.model_version == model_version)
    ).scalar_one_or_none()
    if target is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Model version '{model_version}' not found in registry.",
        )
    if target.status not in ("ARCHIVED", "ACTIVE"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot roll back to model in status '{target.status}'. Only ARCHIVED versions are eligible.",
        )

    prev_active = db.execute(
        select(ModelRegistryRecord).where(ModelRegistryRecord.status == "ACTIVE")
    ).scalar_one_or_none()
    prev_version = prev_active.model_version if prev_active else None

    if prev_active and prev_active.id != target.id:
        prev_active.status = "ARCHIVED"

    target.status = "ACTIVE"
    target.approved_by = actor.id
    target.approved_at = datetime.now(timezone.utc)

    index = load_registry_index()
    if model_version in index.get("models", {}):
        for v_key, entry in index["models"].items():
            if entry.get("status") == "ACTIVE":
                entry["status"] = "ARCHIVED"
        index["models"][model_version]["status"] = "ACTIVE"
        index["active_version"] = model_version
        _save_registry_index(index)

    record_audit(
        db,
        action="MODEL_ROLLED_BACK",
        entity_type="model_registry",
        entity_id=model_version,
        actor=actor,
        before_state={"active_version": prev_version},
        after_state={"active_version": model_version, "reason": reason},
    )
    db.commit()
    db.refresh(target)
    return target
