"""Automated tests for Milestone 2 — ML Pipeline, Splitting, Registry & SHAP."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import pytest

from backend.ml.data.schema import LEAKAGE_FORBIDDEN_COLUMNS
from backend.ml.features.engineer import AmendmentFeatureEngineer, select_feature_frame
from backend.ml.preprocessing.splitting import create_policy_time_splits
from backend.ml.registry.model_registry import (
    INDEX_PATH,
    REGISTRY_DIR,
    classify_risk_tier,
    predict_risk,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
DATASET_PATH = REPO_ROOT / "datasets" / "processed" / "unified_amendments_dataset.parquet"


def test_policy_time_splits_zero_leakage_and_no_pending() -> None:
    df = pd.read_parquet(DATASET_PATH)
    splits = create_policy_time_splits(df, train_frac=0.65, val_frac=0.15)

    p_train = set(splits.train["policy_id"])
    p_val = set(splits.val["policy_id"])
    p_test = set(splits.test["policy_id"])
    p_hold = set(splits.holdout_templates["policy_id"])

    assert len(p_train & p_val) == 0
    assert len(p_train & p_test) == 0
    assert len(p_val & p_test) == 0
    assert len((p_train | p_val | p_test) & p_hold) == 0
    assert splits.split_metadata["excluded_pending_rows"] > 0

    for part in (splits.train, splits.val, splits.test, splits.holdout_templates):
        assert (part["outcome_status"] != "PENDING").all()
        assert part["adverse_outcome"].isin([0, 1]).all()

    assert pd.to_datetime(splits.train["policy_start_date"]).max() <= pd.to_datetime(splits.val["policy_start_date"]).min()
    assert pd.to_datetime(splits.val["policy_start_date"]).max() <= pd.to_datetime(splits.test["policy_start_date"]).min()


def test_feature_engineer_blocks_leakage_columns() -> None:
    df = pd.read_parquet(DATASET_PATH).head(5)
    eng = AmendmentFeatureEngineer()
    for forbidden in ("adverse_outcome", "underwriter_review_outcome", "scenario_template_id"):
        assert forbidden in LEAKAGE_FORBIDDEN_COLUMNS
        with pytest.raises(ValueError, match="Leakage-forbidden"):
            eng.fit(df)  # full unified df contains forbidden columns


def test_all_three_algorithms_benchmarked_with_subgroup_and_holdout_metrics() -> None:
    assert INDEX_PATH.exists(), "registry_index.json missing — run train_models first"
    comp_path = REGISTRY_DIR / "model_comparison_v1.0.0.json"
    assert comp_path.exists(), "model_comparison_v1.0.0.json missing"

    with comp_path.open(encoding="utf-8") as f:
        comp = json.load(f)

    assert set(comp["models"].keys()) == {"logistic_regression", "random_forest", "xgboost"}
    assert comp["selected_model_key"] in comp["models"]

    for key, res in comp["models"].items():
        auc = res["test"]["overall"]["roc_auc"]
        pr = res["test"]["overall"]["pr_auc"]
        assert 0.55 < auc < 0.96, f"Suspicious ROC-AUC for {key}: {auc}"
        assert 0.25 < pr < 0.96, f"Suspicious PR-AUC for {key}: {pr}"
        assert set(res["test"]["by_vehicle_category"].keys()) == {"PRIVATE_CAR", "TWO_WHEELER"}
        assert set(res["test"]["by_amendment_category"].keys()) == {
            "VEHICLE_INFO",
            "COVERAGE_IDV",
            "OWNERSHIP_USAGE",
            "CLAIMS_RISK",
        }
        assert res["holdout_templates"]["overall"]["n_samples"] > 0


def test_saved_active_model_loads_and_matches_prediction_contract() -> None:
    df = pd.read_parquet(DATASET_PATH).head(5)
    X_raw = select_feature_frame(df)
    preds = predict_risk(X_raw, include_explanations=True, top_k_factors=4)
    assert len(preds) == 5
    for p in preds:
        assert 0.0 <= p["risk_probability"] <= 1.0
        assert abs(p["risk_probability_pct"] - round(p["risk_probability"] * 100.0, 2)) < 0.05
        assert p["risk_tier"] in {"LOW", "MEDIUM", "HIGH"}
        assert p["model_version"] == "v1.0.0"
        assert "predicted_at" in p
        assert "NOT causal" in p["explanation_disclaimer"]
        assert isinstance(p["risk_increasing_factors"], list)
        assert isinstance(p["risk_decreasing_factors"], list)


def test_configurable_thresholds_adjust_risk_tier_deterministically() -> None:
    assert classify_risk_tier(0.15, low_max=0.25, medium_max=0.60) == "LOW"
    assert classify_risk_tier(0.40, low_max=0.25, medium_max=0.60) == "MEDIUM"
    assert classify_risk_tier(0.75, low_max=0.25, medium_max=0.60) == "HIGH"
    assert classify_risk_tier(0.40, low_max=0.50, medium_max=0.80) == "LOW"
    with pytest.raises(ValueError):
        classify_risk_tier(0.5, low_max=0.7, medium_max=0.4)


def test_predict_risk_rejects_leakage_columns() -> None:
    df = pd.read_parquet(DATASET_PATH).head(2)
    with pytest.raises(ValueError, match="Leakage-forbidden"):
        predict_risk(df)
