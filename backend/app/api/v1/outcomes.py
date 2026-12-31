"""Outcome observation window and late-reported dispute recording endpoints.

Never coerces PENDING outcomes to 0 and NEVER automatically triggers retraining.
"""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.core.database import get_db
from backend.app.core.deps import get_current_user, require_roles
from backend.app.models.entities import (
    ROLE_AUDITOR_MANAGER,
    ROLE_UNDERWRITER,
    OutcomeRecord,
    User,
)
from backend.app.schemas.governance import OutcomeRead, OutcomeUpdateRequest
from backend.app.services.audit_service import record_audit

router = APIRouter(tags=["outcomes"])


@router.get("/amendments/{amendment_id}/outcomes", response_model=OutcomeRead)
def get_amendment_outcome(
    amendment_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> OutcomeRecord:
    rec = db.execute(
        select(OutcomeRecord).where(OutcomeRecord.amendment_id == amendment_id)
    ).scalar_one_or_none()
    if rec is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Outcome record not found.")
    return rec


@router.patch("/outcomes/{outcome_id}", response_model=OutcomeRead)
def update_outcome(
    outcome_id: int,
    body: OutcomeUpdateRequest,
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles(ROLE_UNDERWRITER, ROLE_AUDITOR_MANAGER)),
) -> OutcomeRecord:
    rec = db.get(OutcomeRecord, outcome_id)
    if rec is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Outcome record not found.")

    recorded_dt = body.outcome_recorded_date or date.today()

    # Prevent closing an outcome as NO_ADVERSE before the observation window matures
    if body.outcome_status == "NO_ADVERSE" and recorded_dt < rec.observation_end_date:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Cannot record NO_ADVERSE before observation window ends ({rec.observation_end_date}). "
                "Incomplete records must remain PENDING."
            ),
        )

    before = {
        "outcome_status": rec.outcome_status,
        "adverse_outcome": rec.adverse_outcome,
        "is_late_reported": rec.is_late_reported,
    }

    rec.outcome_status = body.outcome_status
    if body.outcome_status == "PENDING":
        rec.adverse_outcome = None
        rec.claim_dispute_flag = None
        rec.amendment_rejection_reversal_flag = None
        rec.material_admin_inconsistency_flag = None
        rec.outcome_recorded_date = None
        rec.is_late_reported = False
    elif body.outcome_status == "NO_ADVERSE":
        rec.adverse_outcome = 0
        rec.claim_dispute_flag = 0
        rec.amendment_rejection_reversal_flag = 0
        rec.material_admin_inconsistency_flag = 0
        rec.outcome_recorded_date = recorded_dt
        rec.is_late_reported = False
    else:  # ADVERSE
        rec.claim_dispute_flag = int(body.claim_dispute_flag or 0)
        rec.amendment_rejection_reversal_flag = int(body.amendment_rejection_reversal_flag or 0)
        rec.material_admin_inconsistency_flag = int(body.material_admin_inconsistency_flag or 0)
        rec.adverse_outcome = 1
        rec.outcome_recorded_date = recorded_dt
        rec.is_late_reported = bool(body.is_late_reported or recorded_dt > rec.policy_expiry_date)

    rec.notes = body.notes
    rec.recorded_by = actor.id

    record_audit(
        db,
        action="OUTCOME_RECORD_UPDATED",
        entity_type="outcome_record",
        entity_id=rec.id,
        actor=actor,
        before_state=before,
        after_state={
            "outcome_status": rec.outcome_status,
            "adverse_outcome": rec.adverse_outcome,
            "claim_dispute_flag": rec.claim_dispute_flag,
            "amendment_rejection_reversal_flag": rec.amendment_rejection_reversal_flag,
            "material_admin_inconsistency_flag": rec.material_admin_inconsistency_flag,
            "is_late_reported": rec.is_late_reported,
        },
    )
    db.commit()
    db.refresh(rec)
    return rec
