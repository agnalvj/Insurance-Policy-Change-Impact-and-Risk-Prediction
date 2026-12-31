"""Leakage-free preprocessing pipeline and Platt-calibrated model wrapper."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from backend.ml.features.engineer import (
    ALL_NUMERIC_FEATURES,
    CATEGORICAL_FEATURES,
    AmendmentFeatureEngineer,
)


def _safe_logit(probs: np.ndarray, eps: float = 1e-6) -> np.ndarray:
    p = np.clip(probs, eps, 1.0 - eps)
    return np.log(p / (1.0 - p))


def build_preprocessor() -> Pipeline:
    """Build unfitted sklearn preprocessing pipeline (fitted strictly on train data)."""
    num_pipe = Pipeline(
        steps=[
            ("imputer", SimpleImputer(strategy="median")),
            ("scaler", StandardScaler()),
        ]
    )
    cat_pipe = Pipeline(
        steps=[
            ("imputer", SimpleImputer(strategy="most_frequent")),
            ("onehot", OneHotEncoder(handle_unknown="ignore", sparse_output=False)),
        ]
    )
    col_transformer = ColumnTransformer(
        transformers=[
            ("num", num_pipe, list(ALL_NUMERIC_FEATURES)),
            ("cat", cat_pipe, list(CATEGORICAL_FEATURES)),
        ],
        remainder="drop",
    )
    return Pipeline(
        steps=[
            ("feature_engineer", AmendmentFeatureEngineer()),
            ("column_transformer", col_transformer),
        ]
    )


def get_transformed_feature_names(preprocessor: Pipeline) -> list[str]:
    """Return clean feature names without ColumnTransformer prefixes."""
    ct: ColumnTransformer = preprocessor.named_steps["column_transformer"]
    raw_names = ct.get_feature_names_out().tolist()
    cleaned: list[str] = []
    for name in raw_names:
        if name.startswith("num__"):
            cleaned.append(name[5:])
        elif name.startswith("cat__"):
            cleaned.append(name[5:])
        else:
            cleaned.append(name)
    return cleaned


class CalibratedRiskModel:
    """Wraps preprocessor + base classifier + optional validation Platt calibrator.

    Keeping the base estimator accessible separately from Platt scaling allows
    exact SHAP attribution (`TreeExplainer` / `LinearExplainer`) without wrapper
    opacity, while serving calibrated probabilities for inference and thresholding.
    """

    def __init__(
        self,
        algorithm_name: str,
        preprocessor: Pipeline,
        estimator: Any,
        feature_names: list[str],
    ) -> None:
        self.algorithm_name = algorithm_name
        self.preprocessor = preprocessor
        self.estimator = estimator
        self.feature_names = feature_names
        self.calibrator: LogisticRegression | None = None
        self.calibration_info: dict[str, Any] = {"method": "none", "applied": False}

    def transform(self, X_raw: pd.DataFrame) -> np.ndarray:
        return self.preprocessor.transform(X_raw)

    def predict_raw_proba(self, X_raw: pd.DataFrame) -> np.ndarray:
        Xt = self.transform(X_raw)
        return self.estimator.predict_proba(Xt)[:, 1]

    def predict_proba(self, X_raw: pd.DataFrame) -> np.ndarray:
        raw_p = self.predict_raw_proba(X_raw)
        if self.calibrator is not None:
            logits = _safe_logit(raw_p).reshape(-1, 1)
            cal_p = self.calibrator.predict_proba(logits)[:, 1]
        else:
            cal_p = raw_p
        return np.column_stack([1.0 - cal_p, cal_p])

    def fit_platt_calibrator(self, X_val_raw: pd.DataFrame, y_val: np.ndarray) -> dict[str, Any]:
        """Fit 1D Platt scaling on validation logits; keep only if Brier score improves."""
        raw_p = self.predict_raw_proba(X_val_raw)
        brier_before = float(brier_score_loss(y_val, raw_p))
        logits = _safe_logit(raw_p).reshape(-1, 1)

        platt = LogisticRegression(C=1.0, solver="lbfgs")
        platt.fit(logits, y_val)
        cal_p = platt.predict_proba(logits)[:, 1]
        brier_after = float(brier_score_loss(y_val, cal_p))

        applied = brier_after <= brier_before
        if applied:
            self.calibrator = platt
            method = "platt_sigmoid_on_val"
        else:
            self.calibrator = None
            method = "uncalibrated_raw_better_brier"

        self.calibration_info = {
            "method": method,
            "applied": applied,
            "val_brier_before": round(brier_before, 5),
            "val_brier_after": round(brier_after, 5),
            "selected_val_brier": round(min(brier_before, brier_after), 5),
        }
        return self.calibration_info
