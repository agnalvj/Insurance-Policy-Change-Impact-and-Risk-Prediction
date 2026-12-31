"""Amendment submission, versioning, rules, and ML risk assessment schemas."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class AmendmentPayload(BaseModel):
    amendment_category: Literal[
        "VEHICLE_INFO", "COVERAGE_IDV", "OWNERSHIP_USAGE", "CLAIMS_RISK"
    ]
    amendment_subtype: str = Field(default="REG_DETAIL_UPDATE", max_length=80)
    amendment_effective_date: date
    proposed_idv_inr: float | None = None
    proposed_ncb_pct: int | None = None
    deductible_change_inr: int = 0
    addon_added_count: int = Field(default=0, ge=0, le=10)
    addon_removed_count: int = Field(default=0, ge=0, le=10)
    coverage_upgrade_flag: int = Field(default=0, ge=0, le=1)
    coverage_downgrade_flag: int = Field(default=0, ge=0, le=1)
    ownership_transfer_flag: int = Field(default=0, ge=0, le=1)
    gr17_transfer_delay_days: int = Field(default=0, ge=0, le=365)
    transferor_consent_provided_flag: int = Field(default=1, ge=0, le=1)
    rto_zone_changed_flag: int = Field(default=0, ge=0, le=1)
    rto_state_changed_flag: int = Field(default=0, ge=0, le=1)
    vehicle_spec_changed_flag: int = Field(default=0, ge=0, le=1)
    fuel_or_retrofit_changed_flag: int = Field(default=0, ge=0, le=1)
    usage_personal_risk_shift_flag: int = Field(default=0, ge=0, le=1)
    newly_disclosed_claim_flag: int = Field(default=0, ge=0, le=1)
    prior_claim_count_delta: int = Field(default=0, ge=0, le=10)
    field_change_count: int = Field(default=1, ge=1, le=20)
    required_docs_count: int = Field(default=1, ge=0, le=10)
    docs_uploaded_count: int = Field(default=0, ge=0, le=10)
    amendment_submission_channel: Literal[
        "BRANCH_OPS", "BROKER_PORTAL", "DIRECT_WEB", "CALL_CENTER"
    ] = "BRANCH_OPS"
    notes: str | None = Field(default=None, max_length=1000)


class PreliminaryAssessRequest(BaseModel):
    policy_id: int
    payload: AmendmentPayload


class ShapFactor(BaseModel):
    feature: str
    display_name: str
    shap_value: float
    direction: str


class RecommendedAction(BaseModel):
    action_code: str
    priority: str
    title: str
    rationale: str


class RuleEvaluationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    rule_code: str
    rule_name: str
    severity: str
    passed: bool
    message: str
    details: dict[str, Any] | None = None


class RiskAssessmentRead(BaseModel):
    assessment_stage: str
    risk_probability: float
    risk_probability_pct: float
    risk_tier: str
    risk_increasing_factors: list[ShapFactor]
    risk_decreasing_factors: list[ShapFactor]
    explanation_disclaimer: str
    recommendations: list[RecommendedAction]
    thresholds_used: dict[str, float]
    model_version: str
    predicted_at: datetime


class PreliminaryAssessResponse(BaseModel):
    assessment: RiskAssessmentRead
    rule_evaluations: list[RuleEvaluationRead]
    has_mandatory_failure: bool
    projected_workflow_status: str


class AmendmentCreateRequest(BaseModel):
    policy_id: int
    payload: AmendmentPayload
    change_summary: str | None = "Initial submission"


class AmendmentResubmitRequest(BaseModel):
    payload: AmendmentPayload
    change_summary: str = Field(min_length=3, max_length=500)


class AmendmentVersionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    amendment_id: int
    version_number: int
    amendment_effective_date: date
    payload_snapshot: dict[str, Any]
    change_summary: str | None
    workflow_status_at_submission: str
    submitted_by: int
    created_at: datetime
    rule_evaluations: list[RuleEvaluationRead] = []
    risk_assessments: list[RiskAssessmentRead] = []


class AmendmentSummaryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    amendment_code: str
    policy_id: int
    amendment_category: str
    amendment_subtype: str
    current_version_number: int
    workflow_status: str
    latest_risk_tier: str | None
    latest_risk_probability: float | None
    has_mandatory_failure: bool
    assigned_underwriter_id: int | None
    created_by: int
    created_at: datetime
    updated_at: datetime


class AmendmentDetailRead(AmendmentSummaryRead):
    versions: list[AmendmentVersionRead] = []


class FieldDiff(BaseModel):
    field: str
    from_value: Any
    to_value: Any


class VersionCompareResponse(BaseModel):
    amendment_id: int
    from_version: int
    to_version: int
    payload_diffs: list[FieldDiff]
    from_risk_probability_pct: float | None
    to_risk_probability_pct: float | None
    from_risk_tier: str | None
    to_risk_tier: str | None
    from_model_version: str | None
    to_model_version: str | None
    from_mandatory_failures: int
    to_mandatory_failures: int
