"""Policy management and non-additive policy-level risk summary endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.core.database import get_db
from backend.app.core.deps import get_current_user, require_roles
from backend.app.models.entities import ROLE_POLICY_ADMIN, Policy, User
from backend.app.schemas.policy import PolicyCreate, PolicyRead, PolicyRiskSummary, PolicyUpdate
from backend.app.services.audit_service import record_audit
from backend.app.services.policy_risk_service import compute_policy_risk_summary

router = APIRouter(prefix="/policies", tags=["policies"])


@router.get("", response_model=list[PolicyRead])
def list_policies(
    vehicle_category: str | None = None,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> list[Policy]:
    stmt = select(Policy).order_by(Policy.created_at.desc(), Policy.id.desc())
    if vehicle_category:
        stmt = stmt.where(Policy.vehicle_category == vehicle_category)
    return list(db.execute(stmt).scalars().all())


@router.post("", response_model=PolicyRead, status_code=status.HTTP_201_CREATED)
def create_policy(
    body: PolicyCreate,
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles(ROLE_POLICY_ADMIN)),
) -> Policy:
    if body.policy_expiry_date <= body.policy_start_date:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="policy_expiry_date must be after policy_start_date.",
        )
    existing = db.execute(
        select(Policy).where(Policy.policy_number == body.policy_number)
    ).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Policy number '{body.policy_number}' already exists.",
        )

    policy = Policy(**body.model_dump(), created_by=actor.id)
    db.add(policy)
    db.flush()
    record_audit(
        db,
        action="POLICY_CREATED",
        entity_type="policy",
        entity_id=policy.id,
        actor=actor,
        after_state={"policy_number": policy.policy_number, "vehicle_category": policy.vehicle_category},
    )
    db.commit()
    db.refresh(policy)
    return policy


@router.get("/{policy_id}", response_model=PolicyRead)
def get_policy(
    policy_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> Policy:
    policy = db.get(Policy, policy_id)
    if policy is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Policy not found.")
    return policy


@router.patch("/{policy_id}", response_model=PolicyRead)
def update_policy(
    policy_id: int,
    body: PolicyUpdate,
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles(ROLE_POLICY_ADMIN)),
) -> Policy:
    policy = db.get(Policy, policy_id)
    if policy is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Policy not found.")
    updates = body.model_dump(exclude_unset=True)
    before = {k: getattr(policy, k) for k in updates}
    for k, v in updates.items():
        setattr(policy, k, v)
    record_audit(
        db,
        action="POLICY_UPDATED",
        entity_type="policy",
        entity_id=policy.id,
        actor=actor,
        before_state=before,
        after_state=updates,
    )
    db.commit()
    db.refresh(policy)
    return policy


@router.get("/{policy_id}/risk-summary", response_model=PolicyRiskSummary)
def get_policy_risk_summary(
    policy_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> PolicyRiskSummary:
    policy = db.get(Policy, policy_id)
    if policy is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Policy not found.")
    return compute_policy_risk_summary(db, policy)
