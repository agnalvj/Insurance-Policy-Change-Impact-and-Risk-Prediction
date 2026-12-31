"""Underwriter review queue and human decision endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import case, select
from sqlalchemy.orm import Session

from backend.app.core.database import get_db
from backend.app.core.deps import get_current_user, require_roles
from backend.app.models.entities import (
    ROLE_AUDITOR_MANAGER,
    ROLE_UNDERWRITER,
    Amendment,
    AmendmentVersion,
    UnderwriterReview,
    User,
)
from backend.app.schemas.amendment import AmendmentSummaryRead
from backend.app.schemas.governance import UnderwriterReviewCreate, UnderwriterReviewRead
from backend.app.services.audit_service import record_audit

router = APIRouter(tags=["underwriting"])


@router.get("/underwriter/queue", response_model=list[AmendmentSummaryRead])
def get_underwriter_queue(
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(ROLE_UNDERWRITER, ROLE_AUDITOR_MANAGER)),
) -> list[Amendment]:
    priority_order = case(
        (Amendment.workflow_status == "PRIORITY_UNDERWRITER_REVIEW", 1),
        (Amendment.workflow_status == "BLOCKED_ON_HOLD", 2),
        (Amendment.workflow_status == "UNDERWRITER_REVIEW", 3),
        (Amendment.workflow_status == "SIMPLIFIED_QUEUE", 4),
        else_=5,
    )
    stmt = (
        select(Amendment)
        .where(
            Amendment.workflow_status.in_(
                [
                    "PRIORITY_UNDERWRITER_REVIEW",
                    "BLOCKED_ON_HOLD",
                    "UNDERWRITER_REVIEW",
                    "SIMPLIFIED_QUEUE",
                ]
            )
        )
        .order_by(priority_order, Amendment.latest_risk_probability.desc().nullslast())
    )
    return list(db.execute(stmt).scalars().all())


@router.post(
    "/amendments/{amendment_id}/reviews",
    response_model=UnderwriterReviewRead,
    status_code=status.HTTP_201_CREATED,
)
def submit_review(
    amendment_id: int,
    body: UnderwriterReviewCreate,
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles(ROLE_UNDERWRITER)),
) -> UnderwriterReview:
    amendment = db.get(Amendment, amendment_id)
    if amendment is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Amendment not found.")

    # Mandatory rule failure cannot be silently bypassed via ordinary approval
    if body.decision == "APPROVED" and amendment.has_mandatory_failure:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot approve an amendment with failed mandatory rules. Request correction/resubmission or reject.",
        )

    latest_ver = db.execute(
        select(AmendmentVersion)
        .where(AmendmentVersion.amendment_id == amendment.id)
        .order_by(AmendmentVersion.version_number.desc())
        .limit(1)
    ).scalar_one()

    before_status = amendment.workflow_status
    decision_to_status = {
        "APPROVED": "APPROVED",
        "REJECTED": "REJECTED",
        "INFO_REQUESTED": "INFO_REQUESTED",
    }
    amendment.workflow_status = decision_to_status[body.decision]
    amendment.assigned_underwriter_id = actor.id

    review = UnderwriterReview(
        amendment_id=amendment.id,
        amendment_version_id=latest_ver.id,
        decision=body.decision,
        comments=body.comments,
        reviewer_id=actor.id,
    )
    db.add(review)
    db.flush()

    record_audit(
        db,
        action=f"UNDERWRITER_REVIEW_{body.decision}",
        entity_type="amendment",
        entity_id=amendment.id,
        actor=actor,
        before_state={"workflow_status": before_status},
        after_state={
            "workflow_status": amendment.workflow_status,
            "version_number": latest_ver.version_number,
            "decision": body.decision,
            "comments": body.comments,
        },
    )
    db.commit()
    db.refresh(review)
    return review


@router.get("/amendments/{amendment_id}/reviews", response_model=list[UnderwriterReviewRead])
def list_reviews(
    amendment_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> list[UnderwriterReview]:
    return list(
        db.execute(
            select(UnderwriterReview)
            .where(UnderwriterReview.amendment_id == amendment_id)
            .order_by(UnderwriterReview.created_at.desc())
        ).scalars().all()
    )
