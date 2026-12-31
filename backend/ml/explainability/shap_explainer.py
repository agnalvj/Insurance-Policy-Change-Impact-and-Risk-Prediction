"""SHAP explainability utilities compatible with Logistic Regression, RF, and XGBoost."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
import shap

from backend.ml.features.engineer import format_feature_display_name
from backend.ml.preprocessing.pipeline import CalibratedRiskModel

ASSOCIATION_DISCLAIMER = (
    "Contributing factors reflect statistical associations learned by the ML model "
    "and are NOT causal explanations."
)


def _extract_positive_class_shap(shap_values: Any) -> np.ndarray:
    """Normalize SHAP output to 2D array (n_samples, n_features) for class 1."""
    arr = np.asarray(shap_values)
    if arr.ndim == 3:
        # RandomForestClassifier binary returns (n_samples, n_features, 2)
        return arr[:, :, 1]
    if arr.ndim == 2:
        return arr
    raise ValueError(f"Unexpected SHAP values array shape: {arr.shape}")


def build_shap_explainer(model: CalibratedRiskModel, X_background_transformed: np.ndarray) -> Any:
    """Create the appropriate native SHAP explainer for the selected base estimator."""
    algo = model.algorithm_name.lower()
    if "logistic" in algo:
        return shap.LinearExplainer(model.estimator, X_background_transformed)
    return shap.TreeExplainer(model.estimator)


def compute_global_shap_importance(
    model: CalibratedRiskModel,
    X_raw_df: pd.DataFrame,
    X_background_transformed: np.ndarray,
    max_rows: int = 500,
    top_k: int = 15,
) -> list[dict[str, Any]]:
    """Compute top-k global mean |SHAP| feature associations."""
    sample_df = X_raw_df.iloc[:max_rows] if len(X_raw_df) > max_rows else X_raw_df
    Xt = model.transform(sample_df)
    explainer = build_shap_explainer(model, X_background_transformed)
    sv = _extract_positive_class_shap(explainer.shap_values(Xt))
    mean_abs = np.mean(np.abs(sv), axis=0)
    order = np.argsort(mean_abs)[::-1][:top_k]

    results: list[dict[str, Any]] = []
    for idx in order:
        feat = model.feature_names[int(idx)]
        results.append(
            {
                "feature": feat,
                "display_name": format_feature_display_name(feat),
                "mean_abs_shap": round(float(mean_abs[int(idx)]), 5),
            }
        )
    return results


def explain_prediction_rows(
    model: CalibratedRiskModel,
    X_raw_df: pd.DataFrame,
    X_background_transformed: np.ndarray,
    top_k: int = 5,
) -> list[dict[str, Any]]:
    """Generate per-row risk-increasing and risk-decreasing SHAP factor lists."""
    Xt = model.transform(X_raw_df)
    explainer = build_shap_explainer(model, X_background_transformed)
    sv = _extract_positive_class_shap(explainer.shap_values(Xt))

    explanations: list[dict[str, Any]] = []
    for i in range(sv.shape[0]):
        row_sv = sv[i]
        pos_idx = [int(j) for j in np.argsort(row_sv)[::-1] if row_sv[j] > 1e-6][:top_k]
        neg_idx = [int(j) for j in np.argsort(row_sv) if row_sv[j] < -1e-6][:top_k]

        increasing = [
            {
                "feature": model.feature_names[j],
                "display_name": format_feature_display_name(model.feature_names[j]),
                "shap_value": round(float(row_sv[j]), 5),
                "direction": "INCREASES_RISK",
            }
            for j in pos_idx
        ]
        decreasing = [
            {
                "feature": model.feature_names[j],
                "display_name": format_feature_display_name(model.feature_names[j]),
                "shap_value": round(float(row_sv[j]), 5),
                "direction": "DECREASES_RISK",
            }
            for j in neg_idx
        ]
        explanations.append(
            {
                "risk_increasing_factors": increasing,
                "risk_decreasing_factors": decreasing,
                "explanation_disclaimer": ASSOCIATION_DISCLAIMER,
            }
        )
    return explanations
