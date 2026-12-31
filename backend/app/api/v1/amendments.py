"""Amendment submission, preliminary risk preview, immutable versioning & diffs."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from backend.app.core.database import get_db
from backend.app.core.deps import get_current_user, require_roles
from backend.app.models.entities import (
    ROLE_POLICY_ADMIN,
    Amendment,
    AmendmentVersion,
    Policy,
    User,
)
from backend.app.schemas.amendment import (
    AmendmentCreateRequest,
    AmendmentDetailRead,
    AmendmentResubmitRequest,
    AmendmentSummaryRead,
    AmendmentVersionRead,
    PreliminaryAssessRequest,
    PreliminaryAssessResponse,
    RuleEvaluationRead,
    VersionCompareResponse,
)
from backend.app.services.amendment_service import (
    compare_amendment_versions,
    create_amendment,
    create_amendment_version,
    run_preliminary_assessment,
    serialize_assessment,
)

router = APIRouter(prefix="/amendments", tags=["amendments"])


def _serialize_version(ver: AmendmentVersion) -> AmendmentVersionRead:
    return AmendmentVersionRead(
        id=ver.id,
        amendment_id=ver.amendment_id,
        version_number=ver.version_number,
        amendment_effective_date=ver.amendment_effective_date,
        payload_snapshot=ver.payload_snapshot,
        change_summary=ver.change_summary,
        workflow_status_at_submission=ver.workflow_status_at_submission,
        submitted_by=ver.submitted_by,
        created_at=ver.created_at,
        rule_evaluations=[RuleEvaluationRead.model_validate(r) for r in ver.rule_evaluations],
        risk_assessments=[serialize_assessment(ra) for ra in ver.risk_assessments],
    )


def _load_amendment_detail(db: Session, amendment_id: int) -> AmendmentDetailRead:
    amd = db.execute(
        select(Amendment)
        .options(
            joinedload(Amendment.versions).joinedload(AmendmentVersion.rule_evaluations),
            joinedload(Amendment.versions).joinedload(AmendmentVersion.risk_assessments),
        )
        .where(Amendment.id == amendment_id)
    ).unique().scalar_one_or_none()
    if amd is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Amendment not found.")

    base = AmendmentSummaryRead.model_validate(amd)
    return AmendmentDetailRead(
        **base.model_dump(),
        versions=[_serialize_version(v) for v in amd.versions],
    )


@router.post("/preliminary-assess", response_model=PreliminaryAssessResponse)
def preliminary_assess(
    body: PreliminaryAssessRequest,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(ROLE_POLICY_ADMIN)),
) -> PreliminaryAssessResponse:
    policy = db.get(Policy, body.policy_id)
    if policy is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Policy not found.")
    return run_preliminary_assessment(db, policy, body.payload)


@router.get("", response_model=list[AmendmentSummaryRead])
def list_amendments(
    policy_id: int | None = None,
    workflow_status: str | None = None,
    risk_tier: str | None = None,
    amendment_category: str | None = None,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> list[Amendment]:
    stmt = select(Amendment).order_by(Amendment.updated_at.desc(), Amendment.id.desc())
    if policy_id is not None:
        stmt = stmt.where(Amendment.policy_id == policy_id)
    if workflow_status:
        stmt = stmt.where(Amendment.workflow_status == workflow_status)
    if risk_tier:
        stmt = stmt.where(Amendment.latest_risk_tier == risk_tier)
    if amendment_category:
        stmt = stmt.where(Amendment.amendment_category == amendment_category)
    return list(db.execute(stmt).scalars().all())


@router.post("", response_model=AmendmentDetailRead, status_code=status.HTTP_201_CREATED)
def submit_amendment(
    body: AmendmentCreateRequest,
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles(ROLE_POLICY_ADMIN)),
) -> AmendmentDetailRead:
    policy = db.get(Policy, body.policy_id)
    if policy is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Policy not found.")
    amendment = create_amendment(
        db,
        policy=policy,
        payload=body.payload,
        change_summary=body.change_summary,
        actor=actor,
    )
    return _load_amendment_detail(db, amendment.id)


@router.get("/{amendment_id}", response_model=AmendmentDetailRead)
def get_amendment(
    amendment_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> AmendmentDetailRead:
    return _load_amendment_detail(db, amendment_id)


@router.get("/{amendment_id}/versions", response_model=list[AmendmentVersionRead])
def list_versions(
    amendment_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> list[AmendmentVersionRead]:
    detail = _load_amendment_detail(db, amendment_id)
    return detail.versions


@router.post(
    "/{amendment_id}/versions",
    response_model=AmendmentVersionRead,
    status_code=status.HTTP_201_CREATED,
)
def resubmit_amendment_version(
    amendment_id: int,
    body: AmendmentResubmitRequest,
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles(ROLE_POLICY_ADMIN)),
) -> AmendmentVersionRead:
    amendment = db.get(Amendment, amendment_id)
    if amendment is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Amendment not found.")
    policy = db.get(Policy, amendment.policy_id)
    if policy is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Parent policy not found.")
    ver = create_amendment_version(
        db,
        amendment=amendment,
        policy=policy,
        payload=body.payload,
        change_summary=body.change_summary,
        actor=actor,
    )
    loaded = db.execute(
        select(AmendmentVersion)
        .options(
            joinedload(AmendmentVersion.rule_evaluations),
            joinedload(AmendmentVersion.risk_assessments),
        )
        .where(AmendmentVersion.id == ver.id)
    ).unique().scalar_one()
    return _serialize_version(loaded)


@router.get(
    "/{amendment_id}/versions/{v_from}/compare/{v_to}",
    response_model=VersionCompareResponse,
)
def compare_versions(
    amendment_id: int,
    v_from: int,
    v_to: int,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> VersionCompareResponse:
    amendment = db.get(Amendment, amendment_id)
    if amendment is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Amendment not found.")
    return compare_amendment_versions(db, amendment, v_from, v_to)
