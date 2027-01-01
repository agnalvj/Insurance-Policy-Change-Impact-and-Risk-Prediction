"""PostgreSQL-first SQLAlchemy 2.0 ORM models (all 14 core tables).

Uses `JSON().with_variant(JSONB(), "postgresql")` so PostgreSQL gets native JSONB
while isolated automated tests can run cleanly on SQLite.

Append-only immutability:
`amendment_versions`, `risk_assessments`, `rule_evaluations`, `document_ocr_extractions`,
`underwriter_reviews`, `risk_threshold_configs`, and `audit_logs` are never overwritten in place.
"""

from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.core.database import Base

JSONType = JSON().with_variant(JSONB(), "postgresql")

# Role constants (3 MVP roles — no separate Admin role, no public self-registration)
ROLE_POLICY_ADMIN = "POLICY_ADMIN"
ROLE_UNDERWRITER = "UNDERWRITER"
ROLE_AUDITOR_MANAGER = "AUDITOR_MANAGER"


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    full_name: Mapped[str] = mapped_column(String(150), nullable=False)
    role: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )


class PasswordResetToken(Base):
    __tablename__ = "password_reset_tokens"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)


class Policy(Base):
    __tablename__ = "policies"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    policy_number: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    vehicle_category: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    make: Mapped[str] = mapped_column(String(80), nullable=False)
    model: Mapped[str] = mapped_column(String(80), nullable=False)
    variant: Mapped[str] = mapped_column(String(80), default="Standard", nullable=False)
    segment: Mapped[str] = mapped_column(String(60), default="Hatchback", nullable=False)
    fuel_type: Mapped[str] = mapped_column(String(30), default="PETROL", nullable=False)
    cubic_capacity: Mapped[int] = mapped_column(Integer, nullable=False)
    vehicle_age_years: Mapped[float] = mapped_column(Float, nullable=False)
    registration_number: Mapped[str] = mapped_column(String(32), default="MH-01-AB-1234", nullable=False)
    rto_city: Mapped[str] = mapped_column(String(80), default="Mumbai", nullable=False)
    rto_state: Mapped[str] = mapped_column(String(80), default="Maharashtra", nullable=False)
    rto_zone: Mapped[str] = mapped_column(String(16), default="ZONE_A", nullable=False)
    owner_name: Mapped[str] = mapped_column(String(150), nullable=False)
    owner_age_years: Mapped[int] = mapped_column(Integer, default=35, nullable=False)
    policy_type: Mapped[str] = mapped_column(String(32), nullable=False)
    policy_start_date: Mapped[date] = mapped_column(Date, nullable=False)
    policy_expiry_date: Mapped[date] = mapped_column(Date, nullable=False)
    policy_tenure_years: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    ex_showroom_price_inr: Mapped[float] = mapped_column(Float, nullable=False)
    current_idv_inr: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    current_ncb_pct: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    voluntary_deductible_inr: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    addon_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    prior_claim_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    claim_free_years: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    od_premium_inr: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    tp_premium_inr: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    total_premium_inr: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    data_provenance: Mapped[str] = mapped_column(String(20), default="synthetic", nullable=False)
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )

    amendments: Mapped[list["Amendment"]] = relationship(back_populates="policy")


class Amendment(Base):
    __tablename__ = "amendments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    amendment_code: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    policy_id: Mapped[int] = mapped_column(ForeignKey("policies.id", ondelete="CASCADE"), index=True, nullable=False)
    amendment_category: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    amendment_subtype: Mapped[str] = mapped_column(String(80), nullable=False)
    current_version_number: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    workflow_status: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    latest_risk_tier: Mapped[str | None] = mapped_column(String(16), index=True, nullable=True)
    latest_risk_probability: Mapped[float | None] = mapped_column(Float, nullable=True)
    has_mandatory_failure: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    assigned_underwriter_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )

    policy: Mapped["Policy"] = relationship(back_populates="amendments")
    versions: Mapped[list["AmendmentVersion"]] = relationship(
        back_populates="amendment", order_by="AmendmentVersion.version_number"
    )


class AmendmentVersion(Base):
    __tablename__ = "amendment_versions"
    __table_args__ = (
        UniqueConstraint("amendment_id", "version_number", name="uq_amendment_version_number"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    amendment_id: Mapped[int] = mapped_column(ForeignKey("amendments.id", ondelete="CASCADE"), index=True, nullable=False)
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    amendment_effective_date: Mapped[date] = mapped_column(Date, nullable=False)
    payload_snapshot: Mapped[dict[str, Any]] = mapped_column(JSONType, nullable=False)
    change_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    workflow_status_at_submission: Mapped[str] = mapped_column(String(40), nullable=False)
    submitted_by: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)

    amendment: Mapped["Amendment"] = relationship(back_populates="versions")
    risk_assessments: Mapped[list["RiskAssessment"]] = relationship(back_populates="amendment_version")
    rule_evaluations: Mapped[list["RuleEvaluation"]] = relationship(back_populates="amendment_version")
    documents: Mapped[list["AmendmentDocument"]] = relationship(back_populates="amendment_version")


class RiskAssessment(Base):
    __tablename__ = "risk_assessments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    amendment_version_id: Mapped[int] = mapped_column(
        ForeignKey("amendment_versions.id", ondelete="CASCADE"), index=True, nullable=False
    )
    assessment_stage: Mapped[str] = mapped_column(String(20), nullable=False)  # PRELIMINARY | FINAL
    risk_probability: Mapped[float] = mapped_column(Float, nullable=False)
    risk_probability_pct: Mapped[float] = mapped_column(Float, nullable=False)
    risk_tier: Mapped[str] = mapped_column(String(16), nullable=False)  # LOW | MEDIUM | HIGH
    shap_increasing: Mapped[list[dict[str, Any]]] = mapped_column(JSONType, nullable=False)
    shap_decreasing: Mapped[list[dict[str, Any]]] = mapped_column(JSONType, nullable=False)
    explanation_disclaimer: Mapped[str] = mapped_column(Text, nullable=False)
    recommendations: Mapped[list[dict[str, Any]]] = mapped_column(JSONType, nullable=False)
    thresholds_used: Mapped[dict[str, Any]] = mapped_column(JSONType, nullable=False)
    threshold_config_id: Mapped[int | None] = mapped_column(ForeignKey("risk_threshold_configs.id"), nullable=True)
    model_version: Mapped[str] = mapped_column(String(64), nullable=False)
    predicted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)

    amendment_version: Mapped["AmendmentVersion"] = relationship(back_populates="risk_assessments")


class RuleEvaluation(Base):
    __tablename__ = "rule_evaluations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    amendment_version_id: Mapped[int] = mapped_column(
        ForeignKey("amendment_versions.id", ondelete="CASCADE"), index=True, nullable=False
    )
    rule_code: Mapped[str] = mapped_column(String(80), nullable=False)
    rule_name: Mapped[str] = mapped_column(String(150), nullable=False)
    severity: Mapped[str] = mapped_column(String(20), nullable=False)  # MANDATORY | WARNING
    passed: Mapped[bool] = mapped_column(Boolean, nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    details: Mapped[dict[str, Any] | None] = mapped_column(JSONType, nullable=True)
    evaluated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)

    amendment_version: Mapped["AmendmentVersion"] = relationship(back_populates="rule_evaluations")


class OutcomeRecord(Base):
    __tablename__ = "outcome_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    amendment_id: Mapped[int] = mapped_column(
        ForeignKey("amendments.id", ondelete="CASCADE"), unique=True, index=True, nullable=False
    )
    amendment_effective_date: Mapped[date] = mapped_column(Date, nullable=False)
    policy_expiry_date: Mapped[date] = mapped_column(Date, nullable=False)
    reporting_lag_days: Mapped[int] = mapped_column(Integer, default=90, nullable=False)
    observation_end_date: Mapped[date] = mapped_column(Date, nullable=False)
    outcome_status: Mapped[str] = mapped_column(String(32), default="PENDING", nullable=False)  # PENDING | ADVERSE | NO_ADVERSE
    adverse_outcome: Mapped[int | None] = mapped_column(Integer, nullable=True)  # NULL when PENDING
    claim_dispute_flag: Mapped[int | None] = mapped_column(Integer, nullable=True)
    amendment_rejection_reversal_flag: Mapped[int | None] = mapped_column(Integer, nullable=True)
    material_admin_inconsistency_flag: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_late_reported: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    outcome_recorded_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    recorded_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )


class AmendmentDocument(Base):
    __tablename__ = "amendment_documents"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    amendment_version_id: Mapped[int] = mapped_column(
        ForeignKey("amendment_versions.id", ondelete="CASCADE"), index=True, nullable=False
    )
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    stored_filename: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    content_type: Mapped[str] = mapped_column(String(100), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256_checksum: Mapped[str] = mapped_column(String(64), nullable=False)
    document_type: Mapped[str] = mapped_column(String(64), default="SUPPORTING_PDF", nullable=False)
    uploaded_by: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    uploaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)

    amendment_version: Mapped["AmendmentVersion"] = relationship(back_populates="documents")
    ocr_extractions: Mapped[list["DocumentOcrExtraction"]] = relationship(
        back_populates="document",
        order_by="DocumentOcrExtraction.run_number",
        cascade="all, delete-orphan",
    )

    @property
    def latest_ocr(self) -> "DocumentOcrExtraction | None":
        return self.ocr_extractions[-1] if self.ocr_extractions else None


class DocumentOcrExtraction(Base):
    __tablename__ = "document_ocr_extractions"
    __table_args__ = (
        UniqueConstraint("document_id", "run_number", name="uq_doc_ocr_run_number"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    document_id: Mapped[int] = mapped_column(
        ForeignKey("amendment_documents.id", ondelete="CASCADE"), index=True, nullable=False
    )
    run_number: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="QUEUED", nullable=False)  # QUEUED | PROCESSING | COMPLETED | FAILED
    engine_name: Mapped[str] = mapped_column(String(80), default="pymupdf+tesseract", nullable=False)
    engine_version: Mapped[str | None] = mapped_column(String(120), nullable=True)
    extraction_mode: Mapped[str] = mapped_column(
        String(32), default="PENDING", nullable=False
    )  # PENDING | NATIVE_TEXT | TESSERACT_OCR | HYBRID | FAILED
    page_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    pages_processed: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    ocr_pages_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    overall_confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    raw_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    extracted_fields: Mapped[dict[str, Any]] = mapped_column(JSONType, default=dict, nullable=False)
    discrepancies: Mapped[list[dict[str, Any]]] = mapped_column(JSONType, default=list, nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    verification_status: Mapped[str] = mapped_column(
        String(24), default="UNVERIFIED", nullable=False
    )  # UNVERIFIED | VERIFIED | FLAGGED_MISMATCH
    verified_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    verification_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    document: Mapped["AmendmentDocument"] = relationship(back_populates="ocr_extractions")


class UnderwriterReview(Base):
    __tablename__ = "underwriter_reviews"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    amendment_id: Mapped[int] = mapped_column(ForeignKey("amendments.id", ondelete="CASCADE"), index=True, nullable=False)
    amendment_version_id: Mapped[int] = mapped_column(
        ForeignKey("amendment_versions.id", ondelete="CASCADE"), index=True, nullable=False
    )
    decision: Mapped[str] = mapped_column(String(32), nullable=False)  # APPROVED | REJECTED | INFO_REQUESTED
    comments: Mapped[str] = mapped_column(Text, nullable=False)
    reviewer_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)


class RiskThresholdConfig(Base):
    __tablename__ = "risk_threshold_configs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    low_max: Mapped[float] = mapped_column(Float, nullable=False)
    medium_max: Mapped[float] = mapped_column(Float, nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, index=True, nullable=False)
    updated_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)


class ModelRegistryRecord(Base):
    __tablename__ = "model_registry"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    model_version: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    algorithm: Mapped[str] = mapped_column(String(80), nullable=False)
    artifact_path: Mapped[str] = mapped_column(String(255), nullable=False)
    artifact_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(32), index=True, nullable=False)  # CANDIDATE | ACTIVE | ARCHIVED | REJECTED
    metrics: Mapped[dict[str, Any]] = mapped_column(JSONType, nullable=False)
    default_thresholds: Mapped[dict[str, Any]] = mapped_column(JSONType, nullable=False)
    approved_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    actor_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), index=True, nullable=True)
    actor_role: Mapped[str | None] = mapped_column(String(40), nullable=True)
    action: Mapped[str] = mapped_column(String(100), index=True, nullable=False)
    entity_type: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    entity_id: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    before_state: Mapped[dict[str, Any] | None] = mapped_column(JSONType, nullable=True)
    after_state: Mapped[dict[str, Any] | None] = mapped_column(JSONType, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, index=True, nullable=False)
