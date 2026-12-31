"""Versioned Joblib model registry and runtime prediction interface for Agnal."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd

from backend.ml.explainability.shap_explainer import explain_prediction_rows
from backend.ml.features.engineer import assert_no_leakage_columns, select_feature_frame
from backend.ml.preprocessing.pipeline import CalibratedRiskModel

ML_DIR = Path(__file__).resolve().parents[1]
SAVED_MODELS_DIR = ML_DIR / "saved_models"
REGISTRY_DIR = ML_DIR / "registry"
INDEX_PATH = REGISTRY_DIR / "registry_index.json"


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _schema_hash(feature_names: list[str]) -> str:
    joined = "|".join(feature_names).encode("utf-8")
    return hashlib.sha256(joined).hexdigest()[:16]


def load_registry_index() -> dict[str, Any]:
    if not INDEX_PATH.exists():
        return {"active_version": None, "models": {}}
    with INDEX_PATH.open(encoding="utf-8") as f:
        return json.load(f)


def _save_registry_index(index: dict[str, Any]) -> None:
    REGISTRY_DIR.mkdir(parents=True, exist_ok=True)
    with INDEX_PATH.open("w", encoding="utf-8") as f:
        json.dump(index, f, indent=2)


def save_model_version(
    version: str,
    model: CalibratedRiskModel,
    background_transformed: np.ndarray,
    metadata: dict[str, Any],
    set_active: bool = False,
) -> dict[str, Any]:
    """Persist trained model bundle and update registry index without overwriting prior versions."""
    SAVED_MODELS_DIR.mkdir(parents=True, exist_ok=True)
    REGISTRY_DIR.mkdir(parents=True, exist_ok=True)

    artifact_path = SAVED_MODELS_DIR / f"{version}.joblib"
    trained_at = datetime.now(timezone.utc).isoformat()
    default_thresholds = metadata.get("default_thresholds", {"low_max": 0.30, "medium_max": 0.65})
    feat_hash = _schema_hash(model.feature_names)

    bundle = {
        "model_version": version,
        "algorithm": model.algorithm_name,
        "model": model,
        "background_transformed": background_transformed,
        "default_thresholds": default_thresholds,
        "trained_at": trained_at,
        "feature_schema_hash": feat_hash,
    }
    joblib.dump(bundle, artifact_path)
    artifact_sha256 = _sha256_file(artifact_path)

    full_meta = {
        **metadata,
        "model_version": version,
        "algorithm": model.algorithm_name,
        "artifact_path": f"backend/ml/saved_models/{version}.joblib",
        "artifact_sha256": artifact_sha256,
        "feature_schema_hash": feat_hash,
        "feature_count": len(model.feature_names),
        "trained_at": trained_at,
        "status": "ACTIVE" if set_active else metadata.get("status", "ARCHIVED"),
    }

    meta_path = REGISTRY_DIR / f"{version}_metadata.json"
    with meta_path.open("w", encoding="utf-8") as f:
        json.dump(full_meta, f, indent=2)

    index = load_registry_index()
    if set_active:
        for v_key, entry in index["models"].items():
            if entry.get("status") == "ACTIVE":
                entry["status"] = "ARCHIVED"
        index["active_version"] = version

    index["models"][version] = {
        "model_version": version,
        "algorithm": model.algorithm_name,
        "status": full_meta["status"],
        "artifact_path": full_meta["artifact_path"],
        "metadata_path": f"backend/ml/registry/{version}_metadata.json",
        "artifact_sha256": artifact_sha256,
        "default_thresholds": default_thresholds,
        "trained_at": trained_at,
    }
    _save_registry_index(index)
    return full_meta


def load_model_version(version: str) -> dict[str, Any]:
    artifact_path = SAVED_MODELS_DIR / f"{version}.joblib"
    if not artifact_path.exists():
        raise FileNotFoundError(f"Model artifact not found for version: {version}")
    return joblib.load(artifact_path)


def load_active_model() -> dict[str, Any]:
    index = load_registry_index()
    active_v = index.get("active_version")
    if not active_v:
        raise RuntimeError("No active ML model registered in backend/ml/registry/registry_index.json")
    return load_model_version(active_v)


def classify_risk_tier(prob: float, low_max: float, medium_max: float) -> str:
    """Map calibrated probability [0, 1] into LOW / MEDIUM / HIGH using configurable thresholds."""
    if not (0.0 < low_max < medium_max < 1.0):
        raise ValueError(f"Invalid thresholds: require 0 < low_max ({low_max}) < medium_max ({medium_max}) < 1")
    if prob <= low_max:
        return "LOW"
    if prob <= medium_max:
        return "MEDIUM"
    return "HIGH"


def predict_risk(
    input_df: pd.DataFrame,
    model_version: str | None = None,
    low_max: float | None = None,
    medium_max: float | None = None,
    top_k_factors: int = 5,
    include_explanations: bool = True,
) -> list[dict[str, Any]]:
    """Run prediction (and optional SHAP explanations) using active or specified model version."""
    assert_no_leakage_columns(input_df.columns)
    X_raw = select_feature_frame(input_df)

    bundle = load_model_version(model_version) if model_version else load_active_model()
    model: CalibratedRiskModel = bundle["model"]
    bg_transformed: np.ndarray = bundle["background_transformed"]
    defaults = bundle.get("default_thresholds", {"low_max": 0.30, "medium_max": 0.65})

    eff_low = float(defaults["low_max"] if low_max is None else low_max)
    eff_med = float(defaults["medium_max"] if medium_max is None else medium_max)

    probs = model.predict_proba(X_raw)[:, 1]
    explanations = (
        explain_prediction_rows(model, X_raw, bg_transformed, top_k=top_k_factors)
        if include_explanations
        else None
    )
    predicted_at = datetime.now(timezone.utc).isoformat()

    results: list[dict[str, Any]] = []
    for i, p in enumerate(probs):
        p_val = float(np.clip(p, 0.0, 1.0))
        tier = classify_risk_tier(p_val, eff_low, eff_med)
        item: dict[str, Any] = {
            "risk_probability": round(p_val, 5),
            "risk_probability_pct": round(p_val * 100.0, 2),
            "risk_tier": tier,
            "thresholds_used": {"low_max": eff_low, "medium_max": eff_med},
            "model_version": bundle["model_version"],
            "algorithm": bundle["algorithm"],
            "predicted_at": predicted_at,
        }
        if explanations is not None:
            item["risk_increasing_factors"] = explanations[i]["risk_increasing_factors"]
            item["risk_decreasing_factors"] = explanations[i]["risk_decreasing_factors"]
            item["explanation_disclaimer"] = explanations[i]["explanation_disclaimer"]
        results.append(item)
    return results
