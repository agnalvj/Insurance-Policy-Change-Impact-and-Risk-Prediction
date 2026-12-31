"""Domain-grounded prediction-time feature engineering for Agnal (Milestone 2)."""

from __future__ import annotations

from collections.abc import Iterable

import numpy as np
import pandas as pd
from sklearn.base import BaseEstimator, TransformerMixin

from backend.ml.data.schema import CANDIDATE_FEATURE_COLUMNS, LEAKAGE_FORBIDDEN_COLUMNS

CATEGORICAL_FEATURES: tuple[str, ...] = (
    "vehicle_category",
    "make",
    "segment",
    "fuel_type",
    "rto_zone",
    "policy_type",
    "amendment_category",
    "amendment_subtype",
    "amendment_submission_channel",
)

ENGINEERED_NUMERIC_FEATURES: tuple[str, ...] = (
    "abs_idv_change_pct",
    "idv_deviation_from_expected",
    "is_idv_overvalued_flag",
    "is_gr17_late_transfer_flag",
    "is_transfer_without_consent_flag",
    "missing_docs_count",
    "near_expiry_missing_docs_interaction",
    "rapid_repeat_amendment_flag",
    "is_resubmission_flag",
    "premium_to_idv_ratio",
    "has_any_claim_history_flag",
    "idv_spike_late_policy_interaction",
    "log1p_current_idv",
    "log1p_total_premium",
)

BASE_NUMERIC_FEATURES: tuple[str, ...] = tuple(
    c for c in CANDIDATE_FEATURE_COLUMNS if c not in CATEGORICAL_FEATURES
)

ALL_NUMERIC_FEATURES: tuple[str, ...] = BASE_NUMERIC_FEATURES + ENGINEERED_NUMERIC_FEATURES

FEATURE_DISPLAY_NAMES: dict[str, str] = {
    "doc_completeness_ratio": "Supporting Document Completeness Ratio",
    "required_docs_count": "Required Supporting Documents Count",
    "docs_uploaded_count": "Uploaded Supporting Documents Count",
    "missing_docs_count": "Missing Supporting Documents Count",
    "field_change_count": "Number of Fields Changed",
    "is_near_expiry_flag": "Amendment Near Policy Expiry (<=45 days)",
    "near_expiry_missing_docs_interaction": "Near Expiry x Missing Documents",
    "days_into_policy": "Days Elapsed Into Policy",
    "days_to_expiry": "Days Remaining to Policy Expiry",
    "fraction_of_policy_elapsed": "Fraction of Policy Period Elapsed",
    "prior_amendment_count_on_policy": "Prior Amendments on This Policy",
    "days_since_last_amendment": "Days Since Previous Amendment",
    "rapid_repeat_amendment_flag": "Rapid Repeat Amendment (<30 days)",
    "is_resubmission_flag": "Corrected Resubmission (Version >= 2)",
    "version_number": "Amendment Version Number",
    "idv_change_abs_inr": "Absolute IDV Change (INR)",
    "idv_change_pct": "IDV Change (%)",
    "abs_idv_change_pct": "IDV Change Magnitude (%)",
    "post_idv_to_expected_ratio": "Post-Amendment IDV vs GR-8 Expected Ratio",
    "idv_deviation_from_expected": "IDV Deviation From GR-8 Expected",
    "is_idv_overvalued_flag": "IDV > 115% of GR-8 Expected",
    "idv_spike_late_policy_interaction": "Late-Policy IDV Increase Interaction",
    "ncb_change_delta_pct": "NCB Change Delta (%)",
    "post_ncb_pct": "Post-Amendment NCB (%)",
    "current_ncb_pct": "Current Policy NCB (%)",
    "ncb_claim_conflict_indicator": "NCB / Claim History Conflict Indicator",
    "newly_disclosed_claim_flag": "Newly Disclosed Claim Flag",
    "prior_claim_count": "Prior Claim Count",
    "prior_claim_count_delta": "Additional Prior Claims Disclosed",
    "has_any_claim_history_flag": "Has Any Claim History",
    "ownership_transfer_flag": "Ownership Transfer Flag",
    "gr17_transfer_delay_days": "GR-17 Transfer Delay (Days)",
    "is_gr17_late_transfer_flag": "GR-17 Transfer Beyond 14-Day Window",
    "transferor_consent_provided_flag": "Transferor Consent Provided",
    "is_transfer_without_consent_flag": "Ownership Transfer Without Consent",
    "rto_zone_changed_flag": "RTO Geographical Zone Changed",
    "rto_state_changed_flag": "RTO State Changed",
    "vehicle_spec_changed_flag": "Vehicle Specifications Changed",
    "fuel_or_retrofit_changed_flag": "Fuel / CNG Retrofit Changed",
    "usage_personal_risk_shift_flag": "Usage / Personal Risk Shift",
    "coverage_upgrade_flag": "Coverage Upgrade Flag",
    "coverage_downgrade_flag": "Coverage Downgrade Flag",
    "addon_added_count": "Add-ons Added Count",
    "addon_removed_count": "Add-ons Removed Count",
    "deductible_change_inr": "Voluntary Deductible Change (INR)",
    "voluntary_deductible_inr": "Voluntary Deductible (INR)",
    "addon_count": "Existing Add-on Count",
    "current_idv_inr": "Current IDV (INR)",
    "log1p_current_idv": "Log Current IDV",
    "ex_showroom_price_inr": "Ex-Showroom Price (INR)",
    "od_premium_inr": "Own Damage Premium (INR)",
    "tp_premium_inr": "Third-Party Premium (INR)",
    "total_premium_inr": "Total Annual Premium (INR)",
    "log1p_total_premium": "Log Total Annual Premium",
    "premium_to_idv_ratio": "OD Premium to IDV Ratio",
    "vehicle_age_years": "Vehicle Age (Years)",
    "cubic_capacity": "Engine Cubic Capacity (CC)",
    "owner_age_years": "Registered Owner Age (Years)",
    "policy_tenure_years": "Policy Tenure (Years)",
    "claim_free_years": "Claim-Free Years",
}


def format_feature_display_name(feature_name: str) -> str:
    """Return human-readable Indian motor-insurance label for a transformed feature."""
    if feature_name in FEATURE_DISPLAY_NAMES:
        return FEATURE_DISPLAY_NAMES[feature_name]
    for cat in CATEGORICAL_FEATURES:
        prefix = f"{cat}_"
        if feature_name.startswith(prefix):
            val = feature_name[len(prefix) :].replace("_", " ").title()
            cat_label = cat.replace("_", " ").title()
            return f"{cat_label}: {val}"
    return feature_name.replace("_", " ").title()


def assert_no_leakage_columns(columns: Iterable[str]) -> None:
    """Raise ValueError if any forbidden target/post-hoc/metadata column is present."""
    present = sorted(set(columns).intersection(set(LEAKAGE_FORBIDDEN_COLUMNS)))
    if present:
        raise ValueError(f"Leakage-forbidden columns detected in feature matrix: {present}")


def select_feature_frame(df: pd.DataFrame) -> pd.DataFrame:
    """Return a clean copy containing strictly CANDIDATE_FEATURE_COLUMNS."""
    missing = [c for c in CANDIDATE_FEATURE_COLUMNS if c not in df.columns]
    if missing:
        raise ValueError(f"Missing required candidate feature columns: {missing}")
    return df.loc[:, list(CANDIDATE_FEATURE_COLUMNS)].copy()


class AmendmentFeatureEngineer(BaseEstimator, TransformerMixin):
    """Stateless sklearn transformer adding domain-grounded interaction features.

    Strictly validates against `LEAKAGE_FORBIDDEN_COLUMNS` so target/post-hoc
    fields can never enter training or inference pipelines.
    """

    def fit(self, X: pd.DataFrame, y: pd.Series | None = None) -> "AmendmentFeatureEngineer":
        assert_no_leakage_columns(X.columns)
        missing = [c for c in CANDIDATE_FEATURE_COLUMNS if c not in X.columns]
        if missing:
            raise ValueError(f"Missing required candidate feature columns: {missing}")
        return self

    def transform(self, X: pd.DataFrame) -> pd.DataFrame:
        assert_no_leakage_columns(X.columns)
        out = X.loc[:, list(CANDIDATE_FEATURE_COLUMNS)].copy()

        idv_pct = out["idv_change_pct"].astype(float)
        post_ratio = out["post_idv_to_expected_ratio"].astype(float)
        cur_idv = out["current_idv_inr"].astype(float)
        od_prem = out["od_premium_inr"].astype(float)
        tot_prem = out["total_premium_inr"].astype(float)
        req_docs = out["required_docs_count"].astype(float)
        up_docs = out["docs_uploaded_count"].astype(float)
        doc_comp = out["doc_completeness_ratio"].astype(float)
        near_exp = out["is_near_expiry_flag"].astype(float)
        own_tr = out["ownership_transfer_flag"].astype(float)
        gr17_d = out["gr17_transfer_delay_days"].astype(float)
        consent = out["transferor_consent_provided_flag"].astype(float)
        prior_amd = out["prior_amendment_count_on_policy"].astype(float)
        days_since = out["days_since_last_amendment"].astype(float)
        ver_num = out["version_number"].astype(float)
        prior_clm = out["prior_claim_count"].astype(float)
        clm_delta = out["prior_claim_count_delta"].astype(float)
        frac_el = out["fraction_of_policy_elapsed"].astype(float)

        out["abs_idv_change_pct"] = idv_pct.abs()
        out["idv_deviation_from_expected"] = np.where(post_ratio > 0, (post_ratio - 1.0).abs(), 0.0)
        out["is_idv_overvalued_flag"] = (post_ratio > 1.15).astype(float)
        out["is_gr17_late_transfer_flag"] = ((own_tr == 1) & (gr17_d > 14)).astype(float)
        out["is_transfer_without_consent_flag"] = ((own_tr == 1) & (consent == 0)).astype(float)
        out["missing_docs_count"] = np.maximum(req_docs - up_docs, 0.0)
        out["near_expiry_missing_docs_interaction"] = near_exp * (1.0 - doc_comp)
        out["rapid_repeat_amendment_flag"] = (
            (prior_amd > 0) & (days_since >= 0) & (days_since < 30)
        ).astype(float)
        out["is_resubmission_flag"] = (ver_num >= 2).astype(float)
        out["premium_to_idv_ratio"] = np.where(cur_idv > 0, od_prem / np.maximum(cur_idv, 1.0), 0.0)
        out["has_any_claim_history_flag"] = ((prior_clm + clm_delta) > 0).astype(float)
        out["idv_spike_late_policy_interaction"] = np.maximum(idv_pct, 0.0) * frac_el
        out["log1p_current_idv"] = np.log1p(np.maximum(cur_idv, 0.0))
        out["log1p_total_premium"] = np.log1p(np.maximum(tot_prem, 0.0))

        return out
