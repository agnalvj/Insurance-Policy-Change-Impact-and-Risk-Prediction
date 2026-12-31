"""ML prediction & SHAP explainability service invoking the real active Joblib model."""

from __future__ import annotations

from typing import Any

import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.core.config import get_settings
from backend.app.models.entities import Policy, RiskThresholdConfig
from backend.app.schemas.amendment import AmendmentPayload
from backend.app.services.rules_engine import compute_expected_gr8_idv
from backend.ml.registry.model_registry import predict_risk


def get_active_threshold_config(db: Session) -> tuple[RiskThresholdConfig | None, float, float]:
    """Return active RiskThresholdConfig row and effective (low_max, medium_max)."""
    settings = get_settings()
    cfg = db.execute(
        select(RiskThresholdConfig)
        .where(RiskThresholdConfig.is_active.is_(True))
        .order_by(RiskThresholdConfig.id.desc())
        .limit(1)
    ).scalar_one_or_none()
    if cfg is not None:
        return cfg, float(cfg.low_max), float(cfg.medium_max)
    return None, float(settings.DEFAULT_LOW_RISK_MAX), float(settings.DEFAULT_MEDIUM_RISK_MAX)


def build_feature_row(
    policy: Policy,
    payload: AmendmentPayload,
    *,
    version_number: int = 1,
    prior_amendment_count: int = 0,
    days_since_last_amendment: float = -1.0,
    docs_uploaded_count: int | None = None,
) -> pd.DataFrame:
    """Build exact single-row DataFrame matching CANDIDATE_FEATURE_COLUMNS (no leakage fields)."""
    eff_docs = payload.docs_uploaded_count if docs_uploaded_count is None else docs_uploaded_count
    policy_len = max((policy.policy_expiry_date - policy.policy_start_date).days, 1)
    days_into = max((payload.amendment_effective_date - policy.policy_start_date).days, 0)
    days_to_exp = max((policy.policy_expiry_date - payload.amendment_effective_date).days, 0)
    frac_elapsed = round(min(max(days_into / policy_len, 0.0), 1.0), 4)
    is_near_exp = int(days_to_exp <= 45)

    cur_idv = float(policy.current_idv_inr)
    exp_idv = compute_expected_gr8_idv(policy)
    post_idv = float(payload.proposed_idv_inr) if payload.proposed_idv_inr is not None else cur_idv
    idv_change_abs = round(post_idv - cur_idv, 2)
    idv_change_pct = round(idv_change_abs / cur_idv, 4) if cur_idv > 0 else (0.25 if post_idv > 0 else 0.0)
    post_idv_ratio = round(post_idv / exp_idv, 4) if exp_idv > 0 and post_idv > 0 else 0.0

    cur_ncb = int(policy.current_ncb_pct)
    post_ncb = int(payload.proposed_ncb_pct) if payload.proposed_ncb_pct is not None else cur_ncb
    ncb_delta = post_ncb - cur_ncb
    ncb_claim_conflict = int(
        (post_ncb > 0) and (int(policy.prior_claim_count) + int(payload.prior_claim_count_delta) > 0 or payload.newly_disclosed_claim_flag == 1)
    )
    doc_comp = round(min(eff_docs / max(payload.required_docs_count, 1), 1.0), 4) if payload.required_docs_count > 0 else 1.0

    row = {
        "vehicle_category": policy.vehicle_category,
        "make": policy.make,
        "segment": policy.segment,
        "fuel_type": policy.fuel_type,
        "cubic_capacity": int(policy.cubic_capacity),
        "vehicle_age_years": float(policy.vehicle_age_years),
        "rto_zone": policy.rto_zone,
        "policy_type": policy.policy_type,
        "ex_showroom_price_inr": float(policy.ex_showroom_price_inr),
        "current_idv_inr": cur_idv,
        "current_ncb_pct": cur_ncb,
        "voluntary_deductible_inr": int(policy.voluntary_deductible_inr),
        "addon_count": int(policy.addon_count),
        "prior_claim_count": int(policy.prior_claim_count),
        "claim_free_years": int(policy.claim_free_years),
        "owner_age_years": int(policy.owner_age_years),
        "policy_tenure_years": int(policy.policy_tenure_years),
        "od_premium_inr": float(policy.od_premium_inr),
        "tp_premium_inr": float(policy.tp_premium_inr),
        "total_premium_inr": float(policy.total_premium_inr),
        "amendment_category": payload.amendment_category,
        "amendment_subtype": payload.amendment_subtype,
        "version_number": int(version_number),
        "days_into_policy": int(days_into),
        "days_to_expiry": int(days_to_exp),
        "fraction_of_policy_elapsed": frac_elapsed,
        "is_near_expiry_flag": is_near_exp,
        "prior_amendment_count_on_policy": int(prior_amendment_count),
        "days_since_last_amendment": float(days_since_last_amendment),
        "idv_change_abs_inr": idv_change_abs,
        "idv_change_pct": idv_change_pct,
        "post_idv_to_expected_ratio": post_idv_ratio,
        "ncb_change_delta_pct": int(ncb_delta),
        "post_ncb_pct": int(post_ncb),
        "deductible_change_inr": int(payload.deductible_change_inr),
        "addon_added_count": int(payload.addon_added_count),
        "addon_removed_count": int(payload.addon_removed_count),
        "coverage_upgrade_flag": int(payload.coverage_upgrade_flag),
        "coverage_downgrade_flag": int(payload.coverage_downgrade_flag),
        "ownership_transfer_flag": int(payload.ownership_transfer_flag),
        "gr17_transfer_delay_days": int(payload.gr17_transfer_delay_days),
        "transferor_consent_provided_flag": int(payload.transferor_consent_provided_flag),
        "rto_zone_changed_flag": int(payload.rto_zone_changed_flag),
        "rto_state_changed_flag": int(payload.rto_state_changed_flag),
        "vehicle_spec_changed_flag": int(payload.vehicle_spec_changed_flag),
        "fuel_or_retrofit_changed_flag": int(payload.fuel_or_retrofit_changed_flag),
        "usage_personal_risk_shift_flag": int(payload.usage_personal_risk_shift_flag),
        "newly_disclosed_claim_flag": int(payload.newly_disclosed_claim_flag),
        "prior_claim_count_delta": int(payload.prior_claim_count_delta),
        "ncb_claim_conflict_indicator": ncb_claim_conflict,
        "field_change_count": int(payload.field_change_count),
        "required_docs_count": int(payload.required_docs_count),
        "docs_uploaded_count": int(eff_docs),
        "doc_completeness_ratio": doc_comp,
        "amendment_submission_channel": payload.amendment_submission_channel,
    }
    return pd.DataFrame([row])


def run_ml_prediction(
    db: Session,
    policy: Policy,
    payload: AmendmentPayload,
    *,
    version_number: int = 1,
    prior_amendment_count: int = 0,
    days_since_last_amendment: float = -1.0,
    docs_uploaded_count: int | None = None,
) -> tuple[dict[str, Any], int | None]:
    """Run real ML prediction + SHAP explanation using active model and DB thresholds."""
    cfg, low_max, med_max = get_active_threshold_config(db)
    feature_df = build_feature_row(
        policy,
        payload,
        version_number=version_number,
        prior_amendment_count=prior_amendment_count,
        days_since_last_amendment=days_since_last_amendment,
        docs_uploaded_count=docs_uploaded_count,
    )
    pred = predict_risk(
        feature_df,
        low_max=low_max,
        medium_max=med_max,
        top_k_factors=5,
        include_explanations=True,
    )[0]
    return pred, (cfg.id if cfg else None)
