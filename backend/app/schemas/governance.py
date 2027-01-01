"""Document metadata, underwriter review, outcome tracking & governance schemas."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class OcrExtractedFieldRead(BaseModel):
    value: Any
    confidence: float
    page: int
    method: str
    snippet: str


class OcrDiscrepancyRead(BaseModel):
    code: str
    severity: str
    field: str
    extracted_value: Any
    expected_value: Any
    message: str


class DocumentOcrRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    document_id: int
    run_number: int
    status: str
    engine_name: str
    engine_version: str | None
    extraction_mode: str
    page_count: int
    pages_processed: int
    ocr_pages_count: int
    overall_confidence: float | None
    raw_text: str | None
    extracted_fields: dict[str, OcrExtractedFieldRead]
    discrepancies: list[OcrDiscrepancyRead]
    error_message: str | None
    verification_status: str
    verified_by: int | None
    verified_at: datetime | None
    verification_notes: str | None
    created_by: int | None
    created_at: datetime
    completed_at: datetime | None


class DocumentOcrVerifyRequest(BaseModel):
    verification_status: Literal["VERIFIED", "FLAGGED_MISMATCH"]
    verification_notes: str = Field(min_length=3, max_length=1000)


class DocumentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    amendment_version_id: int
    original_filename: str
    content_type: str
    file_size_bytes: int
    sha256_checksum: str
    document_type: str
    uploaded_by: int
    uploaded_at: datetime
    latest_ocr: DocumentOcrRead | None = None


class UnderwriterReviewCreate(BaseModel):
    decision: Literal["APPROVED", "REJECTED", "INFO_REQUESTED"]
    comments: str = Field(min_length=3, max_length=2000)


class UnderwriterReviewRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    amendment_id: int
    amendment_version_id: int
    decision: str
    comments: str
    reviewer_id: int
    created_at: datetime


class OutcomeUpdateRequest(BaseModel):
    outcome_status: Literal["PENDING", "ADVERSE", "NO_ADVERSE"]
    claim_dispute_flag: Literal[0, 1] | None = None
    amendment_rejection_reversal_flag: Literal[0, 1] | None = None
    material_admin_inconsistency_flag: Literal[0, 1] | None = None
    is_late_reported: bool = False
    outcome_recorded_date: date | None = None
    notes: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def _validate_outcome_consistency(self) -> "OutcomeUpdateRequest":
        flags = [
            self.claim_dispute_flag,
            self.amendment_rejection_reversal_flag,
            self.material_admin_inconsistency_flag,
        ]
        if self.outcome_status == "PENDING":
            if any(f is not None for f in flags):
                raise ValueError("PENDING outcome must keep all granular outcome flags null.")
        elif self.outcome_status == "NO_ADVERSE":
            if any(f == 1 for f in flags):
                raise ValueError("NO_ADVERSE cannot have any granular adverse flag set to 1.")
        elif self.outcome_status == "ADVERSE":
            if not any(f == 1 for f in flags):
                raise ValueError("ADVERSE outcome requires at least one granular flag set to 1.")
        return self


class OutcomeRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    amendment_id: int
    amendment_effective_date: date
    policy_expiry_date: date
    reporting_lag_days: int
    observation_end_date: date
    outcome_status: str
    adverse_outcome: int | None
    claim_dispute_flag: int | None
    amendment_rejection_reversal_flag: int | None
    material_admin_inconsistency_flag: int | None
    is_late_reported: bool
    notes: str | None
    outcome_recorded_date: date | None
    recorded_by: int | None
    updated_at: datetime


class ThresholdUpdateRequest(BaseModel):
    low_max: float = Field(gt=0.0, lt=1.0)
    medium_max: float = Field(gt=0.0, lt=1.0)
    reason: str = Field(min_length=5, max_length=500)

    @model_validator(mode="after")
    def _check_order(self) -> "ThresholdUpdateRequest":
        if self.low_max >= self.medium_max:
            raise ValueError("low_max must be strictly less than medium_max.")
        return self


class ThresholdConfigRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    low_max: float
    medium_max: float
    reason: str
    is_active: bool
    updated_by: int | None
    created_at: datetime


class AuditLogRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    actor_user_id: int | None
    actor_role: str | None
    action: str
    entity_type: str
    entity_id: str
    before_state: dict[str, Any] | None
    after_state: dict[str, Any] | None
    created_at: datetime


class ModelRegistryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    model_version: str
    algorithm: str
    artifact_path: str
    artifact_sha256: str
    status: str
    metrics: dict[str, Any]
    default_thresholds: dict[str, Any]
    approved_by: int | None
    approved_at: datetime | None
    created_at: datetime


class RetrainRequest(BaseModel):
    reason: str = Field(default="Scheduled periodic retraining check", max_length=500)


class ModelActionRequest(BaseModel):
    reason: str = Field(min_length=5, max_length=500)


class AnalyticsDashboardResponse(BaseModel):
    total_policies: int
    total_amendments: int
    total_versions: int
    by_workflow_status: dict[str, int]
    by_risk_tier: dict[str, int]
    by_amendment_category: dict[str, int]
    outcome_status_counts: dict[str, int]
    mandatory_failure_count: int
    active_model_version: str | None
    active_thresholds: dict[str, float]
