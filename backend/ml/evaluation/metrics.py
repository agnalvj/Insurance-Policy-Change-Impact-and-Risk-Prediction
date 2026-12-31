"""Evaluation metrics, subgroup fairness breakdowns, calibration & threshold tuning."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
from sklearn.metrics import (
    average_precision_score,
    brier_score_loss,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)

from backend.ml.data.schema import AMENDMENT_CATEGORIES, VEHICLE_CATEGORIES


def compute_ece(y_true: np.ndarray, y_prob: np.ndarray, n_bins: int = 10) -> float:
    """Compute Expected Calibration Error (ECE) using equal-width bins on [0, 1]."""
    y_true = np.asarray(y_true, dtype=float)
    y_prob = np.asarray(y_prob, dtype=float)
    bins = np.linspace(0.0, 1.0, n_bins + 1)
    ece = 0.0
    n = len(y_true)
    if n == 0:
        return 0.0
    for i in range(n_bins):
        lo, hi = bins[i], bins[i + 1]
        if i == n_bins - 1:
            mask = (y_prob >= lo) & (y_prob <= hi)
        else:
            mask = (y_prob >= lo) & (y_prob < hi)
        count = int(mask.sum())
        if count > 0:
            avg_conf = float(y_prob[mask].mean())
            avg_acc = float(y_true[mask].mean())
            ece += (count / n) * abs(avg_acc - avg_conf)
    return float(ece)


def compute_binary_metrics(
    y_true: np.ndarray,
    y_prob: np.ndarray,
    threshold: float,
) -> dict[str, Any]:
    """Compute full classification, ranking, workload, and calibration metrics."""
    y_true_arr = np.asarray(y_true, dtype=int)
    y_prob_arr = np.asarray(y_prob, dtype=float)
    y_pred = (y_prob_arr >= threshold).astype(int)

    tn, fp, fn, tp = confusion_matrix(y_true_arr, y_pred, labels=[0, 1]).ravel()
    fnr = float(fn / (fn + tp)) if (fn + tp) > 0 else 0.0
    fpr = float(fp / (fp + tn)) if (fp + tn) > 0 else 0.0
    flagged_rate = float(y_pred.mean()) if len(y_pred) > 0 else 0.0

    unique_classes = len(np.unique(y_true_arr))
    roc = float(roc_auc_score(y_true_arr, y_prob_arr)) if unique_classes == 2 else None
    pr = float(average_precision_score(y_true_arr, y_prob_arr)) if unique_classes == 2 else None

    return {
        "n_samples": int(len(y_true_arr)),
        "n_positive": int(y_true_arr.sum()),
        "positive_rate": round(float(y_true_arr.mean()), 4),
        "threshold": round(float(threshold), 4),
        "precision": round(float(precision_score(y_true_arr, y_pred, zero_division=0)), 4),
        "recall": round(float(recall_score(y_true_arr, y_pred, zero_division=0)), 4),
        "f1": round(float(f1_score(y_true_arr, y_pred, zero_division=0)), 4),
        "roc_auc": round(roc, 4) if roc is not None else None,
        "pr_auc": round(pr, 4) if pr is not None else None,
        "fnr": round(fnr, 4),
        "fpr": round(fpr, 4),
        "flagged_rate": round(flagged_rate, 4),
        "brier_score": round(float(brier_score_loss(y_true_arr, y_prob_arr)), 4),
        "ece": round(compute_ece(y_true_arr, y_prob_arr), 4),
        "confusion_matrix": {
            "tn": int(tn),
            "fp": int(fp),
            "fn": int(fn),
            "tp": int(tp),
        },
    }


def evaluate_three_tier_distribution(
    y_true: np.ndarray,
    y_prob: np.ndarray,
    low_max: float,
    medium_max: float,
) -> dict[str, Any]:
    """Summarize volume, adverse count, and observed adverse rate in LOW / MEDIUM / HIGH tiers."""
    y_true_arr = np.asarray(y_true, dtype=int)
    y_prob_arr = np.asarray(y_prob, dtype=float)
    n = max(len(y_true_arr), 1)

    masks = {
        "LOW": y_prob_arr <= low_max,
        "MEDIUM": (y_prob_arr > low_max) & (y_prob_arr <= medium_max),
        "HIGH": y_prob_arr > medium_max,
    }
    out: dict[str, Any] = {}
    for tier, m in masks.items():
        cnt = int(m.sum())
        adv_cnt = int(y_true_arr[m].sum()) if cnt > 0 else 0
        out[tier] = {
            "count": cnt,
            "volume_share": round(cnt / n, 4),
            "adverse_count": adv_cnt,
            "observed_adverse_rate": round(adv_cnt / cnt, 4) if cnt > 0 else 0.0,
        }
    return out


def evaluate_subgroups(
    df: pd.DataFrame,
    y_true: np.ndarray,
    y_prob: np.ndarray,
    threshold: float,
    low_max: float | None = None,
    medium_max: float | None = None,
) -> dict[str, Any]:
    """Evaluate overall and mandatory vehicle & amendment category subgroups."""
    overall = compute_binary_metrics(y_true, y_prob, threshold)

    by_vehicle: dict[str, Any] = {}
    for vcat in VEHICLE_CATEGORIES:
        mask = (df["vehicle_category"] == vcat).to_numpy()
        if mask.sum() > 0:
            by_vehicle[vcat] = compute_binary_metrics(y_true[mask], y_prob[mask], threshold)

    by_category: dict[str, Any] = {}
    for acat in AMENDMENT_CATEGORIES:
        mask = (df["amendment_category"] == acat).to_numpy()
        if mask.sum() > 0:
            by_category[acat] = compute_binary_metrics(y_true[mask], y_prob[mask], threshold)

    all_subgroups = list(by_vehicle.values()) + list(by_category.values())
    aucs = [g["roc_auc"] for g in all_subgroups if g["roc_auc"] is not None]
    fnrs = [g["fnr"] for g in all_subgroups]

    result: dict[str, Any] = {
        "overall": overall,
        "by_vehicle_category": by_vehicle,
        "by_amendment_category": by_category,
        "worst_subgroup_roc_auc": round(min(aucs), 4) if aucs else None,
        "worst_subgroup_fnr": round(max(fnrs), 4) if fnrs else None,
    }
    if low_max is not None and medium_max is not None:
        result["three_tier_distribution"] = evaluate_three_tier_distribution(
            y_true, y_prob, low_max=low_max, medium_max=medium_max
        )
    return result


def sweep_thresholds(
    y_true: np.ndarray,
    y_prob: np.ndarray,
    thresholds: np.ndarray | None = None,
) -> list[dict[str, float]]:
    """Sweep decision thresholds to examine FNR, recall, precision, and workload trade-offs."""
    if thresholds is None:
        thresholds = np.round(np.arange(0.10, 0.81, 0.025), 4)
    rows: list[dict[str, float]] = []
    for t in thresholds:
        m = compute_binary_metrics(y_true, y_prob, float(t))
        rows.append(
            {
                "threshold": float(t),
                "precision": m["precision"],
                "recall": m["recall"],
                "f1": m["f1"],
                "fnr": m["fnr"],
                "fpr": m["fpr"],
                "flagged_rate": m["flagged_rate"],
            }
        )
    return rows


def recommend_risk_thresholds(
    y_val: np.ndarray,
    p_val: np.ndarray,
    target_min_recall: float = 0.85,
) -> dict[str, Any]:
    """Select initial LOW/MEDIUM/HIGH boundaries strictly using validation data.

    - `low_max`: Highest threshold achieving recall >= `target_min_recall` (FNR <= 15%),
      bounded within [0.12, 0.35], keeping genuinely risky cases out of the simplified LOW queue.
    - `medium_max`: Targets a concentrated HIGH-priority queue (~18%–22% of volume) with
      meaningfully elevated adverse rate, bounded within [low_max + 0.15, 0.72].
    """
    candidates = np.round(np.arange(0.12, 0.36, 0.01), 4)
    feasible = []
    for t in candidates:
        m = compute_binary_metrics(y_val, p_val, float(t))
        if m["recall"] >= target_min_recall:
            feasible.append((float(t), m))
    if feasible:
        low_max = feasible[-1][0]
    else:
        # Fallback: pick threshold maximizing F1 weighted toward recall in [0.12, 0.35]
        low_max = float(max(candidates, key=lambda t: compute_binary_metrics(y_val, p_val, float(t))["recall"]))

    hi_min = round(min(low_max + 0.15, 0.70), 2)
    hi_candidates = np.round(np.arange(hi_min, 0.73, 0.01), 4)
    # Choose threshold closest to flagging ~20% of validation amendments for HIGH priority review
    medium_max = float(min(hi_candidates, key=lambda t: abs(float((p_val > t).mean()) - 0.20)))
    medium_max = round(max(medium_max, low_max + 0.15), 2)
    low_max = round(low_max, 2)

    tier_summary = evaluate_three_tier_distribution(y_val, p_val, low_max=low_max, medium_max=medium_max)
    return {
        "low_max": low_max,
        "medium_max": medium_max,
        "binary_operating_threshold": low_max,
        "target_min_recall": target_min_recall,
        "val_tier_distribution": tier_summary,
    }
