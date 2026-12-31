"""Unified dataset schema, domain constants, and leakage guardrails for Agnal.

This module is the single contract shared across:
- Milestone 1: synthetic data generation, validation, and EDA
- Milestone 2: leakage-free ML preprocessing, splitting, training, and evaluation
"""

from __future__ import annotations

VEHICLE_CATEGORIES: tuple[str, ...] = ("PRIVATE_CAR", "TWO_WHEELER")
AMENDMENT_CATEGORIES: tuple[str, ...] = (
    "VEHICLE_INFO",
    "COVERAGE_IDV",
    "OWNERSHIP_USAGE",
    "CLAIMS_RISK",
)
POLICY_TYPES: tuple[str, ...] = ("COMPREHENSIVE", "OD_ONLY", "TP_ONLY")
OUTCOME_STATUSES: tuple[str, ...] = ("PENDING", "ADVERSE", "NO_ADVERSE")
UNDERWRITER_REVIEW_OUTCOMES: tuple[str, ...] = (
    "APPROVED",
    "REJECTED",
    "INFO_REQUESTED_THEN_APPROVED",
    "INFO_REQUESTED_THEN_REJECTED",
)
PROVENANCE_VALUES: tuple[str, ...] = ("public", "derived", "synthetic")
VALID_NCB_SLABS: tuple[int, ...] = (0, 20, 25, 35, 45, 50)
VALID_RTO_ZONES: tuple[str, ...] = ("ZONE_A", "ZONE_B")
DEFAULT_REPORTING_LAG_DAYS: int = 90
DEFAULT_REFERENCE_CUTOFF_DATE: str = "2026-12-30"

# Policy table schema
POLICY_COLUMNS: tuple[str, ...] = (
    "policy_id",
    "vehicle_category",
    "make",
    "model",
    "variant",
    "segment",
    "fuel_type",
    "cubic_capacity",
    "vehicle_age_years",
    "manufacturing_year",
    "rto_city",
    "rto_state",
    "rto_prefix",
    "rto_zone",
    "policy_type",
    "policy_start_date",
    "policy_expiry_date",
    "ex_showroom_price_inr",
    "expected_gr8_idv_inr",
    "current_idv_inr",
    "current_ncb_pct",
    "voluntary_deductible_inr",
    "addon_count",
    "prior_claim_count",
    "claim_free_years",
    "owner_age_years",
    "policy_tenure_years",
    "od_premium_inr",
    "tp_premium_inr",
    "addon_premium_inr",
    "gst_inr",
    "total_premium_inr",
    "is_holdout_scenario_template",
    "data_provenance",
)

# Amendment table schema (one row per submitted amendment version)
AMENDMENT_COLUMNS: tuple[str, ...] = (
    "amendment_id",
    "policy_id",
    "version_number",
    "amendment_category",
    "amendment_subtype",
    "amendment_effective_date",
    "days_into_policy",
    "days_to_expiry",
    "fraction_of_policy_elapsed",
    "is_near_expiry_flag",
    "prior_amendment_count_on_policy",
    "days_since_last_amendment",
    "idv_change_abs_inr",
    "idv_change_pct",
    "post_idv_to_expected_ratio",
    "ncb_change_delta_pct",
    "post_ncb_pct",
    "deductible_change_inr",
    "addon_added_count",
    "addon_removed_count",
    "coverage_upgrade_flag",
    "coverage_downgrade_flag",
    "ownership_transfer_flag",
    "gr17_transfer_delay_days",
    "transferor_consent_provided_flag",
    "rto_zone_changed_flag",
    "rto_state_changed_flag",
    "vehicle_spec_changed_flag",
    "fuel_or_retrofit_changed_flag",
    "usage_personal_risk_shift_flag",
    "newly_disclosed_claim_flag",
    "prior_claim_count_delta",
    "ncb_claim_conflict_indicator",
    "field_change_count",
    "required_docs_count",
    "docs_uploaded_count",
    "doc_completeness_ratio",
    "amendment_submission_channel",
    "underwriter_review_outcome",
    "scenario_template_id",
    "is_holdout_scenario_template",
    "data_provenance",
)

# Outcome table schema (1-to-1 with amendment_id + version_number)
OUTCOME_COLUMNS: tuple[str, ...] = (
    "amendment_id",
    "policy_id",
    "version_number",
    "amendment_effective_date",
    "policy_expiry_date",
    "reporting_lag_days",
    "observation_end_date",
    "outcome_status",
    "adverse_outcome",
    "claim_dispute_flag",
    "amendment_rejection_reversal_flag",
    "material_admin_inconsistency_flag",
    "outcome_recorded_date",
    "is_late_reported",
    "data_provenance",
)

# Columns STRICTLY FORBIDDEN as ML model input features (target, post-hoc,
# identifiers, template labels, and metadata that would cause leakage).
LEAKAGE_FORBIDDEN_COLUMNS: tuple[str, ...] = (
    # Identifiers & raw dates
    "policy_id",
    "amendment_id",
    "rto_prefix",
    "policy_start_date",
    "policy_expiry_date",
    "amendment_effective_date",
    "reporting_lag_days",
    "observation_end_date",
    "outcome_recorded_date",
    # Target & outcome fields
    "outcome_status",
    "adverse_outcome",
    "claim_dispute_flag",
    "amendment_rejection_reversal_flag",
    "material_admin_inconsistency_flag",
    "is_late_reported",
    # Post-submission / non-feature workflow fields
    "underwriter_review_outcome",
    # Synthetic template & provenance metadata (used only for split/audit)
    "scenario_template_id",
    "is_holdout_scenario_template",
    "data_provenance",
    "policy_data_provenance",
    "amendment_data_provenance",
    "outcome_data_provenance",
)

# Prediction-time candidate feature columns for Milestone 2
CANDIDATE_FEATURE_COLUMNS: tuple[str, ...] = (
    # Vehicle & policy baseline
    "vehicle_category",
    "make",
    "segment",
    "fuel_type",
    "cubic_capacity",
    "vehicle_age_years",
    "rto_zone",
    "policy_type",
    "ex_showroom_price_inr",
    "current_idv_inr",
    "current_ncb_pct",
    "voluntary_deductible_inr",
    "addon_count",
    "prior_claim_count",
    "claim_free_years",
    "owner_age_years",
    "policy_tenure_years",
    "od_premium_inr",
    "tp_premium_inr",
    "total_premium_inr",
    # Amendment context & timing
    "amendment_category",
    "amendment_subtype",
    "version_number",
    "days_into_policy",
    "days_to_expiry",
    "fraction_of_policy_elapsed",
    "is_near_expiry_flag",
    "prior_amendment_count_on_policy",
    "days_since_last_amendment",
    # Amendment deltas & objective indicators
    "idv_change_abs_inr",
    "idv_change_pct",
    "post_idv_to_expected_ratio",
    "ncb_change_delta_pct",
    "post_ncb_pct",
    "deductible_change_inr",
    "addon_added_count",
    "addon_removed_count",
    "coverage_upgrade_flag",
    "coverage_downgrade_flag",
    "ownership_transfer_flag",
    "gr17_transfer_delay_days",
    "transferor_consent_provided_flag",
    "rto_zone_changed_flag",
    "rto_state_changed_flag",
    "vehicle_spec_changed_flag",
    "fuel_or_retrofit_changed_flag",
    "usage_personal_risk_shift_flag",
    "newly_disclosed_claim_flag",
    "prior_claim_count_delta",
    "ncb_claim_conflict_indicator",
    "field_change_count",
    "required_docs_count",
    "docs_uploaded_count",
    "doc_completeness_ratio",
    "amendment_submission_channel",
)
