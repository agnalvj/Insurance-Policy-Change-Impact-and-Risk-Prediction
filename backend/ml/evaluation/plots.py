"""Visualization helpers for Milestone 2 ML evaluation reports."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import seaborn as sns
from sklearn.calibration import calibration_curve
from sklearn.metrics import average_precision_score, precision_recall_curve, roc_auc_score, roc_curve

FIGURES_DIR = Path(__file__).resolve().parents[3] / "docs" / "ml" / "figures"


def _setup_style() -> None:
    sns.set_theme(style="whitegrid", palette="deep")
    plt.rcParams.update({"figure.dpi": 130, "savefig.bbox": "tight"})


def save_roc_pr_comparison(
    y_test: np.ndarray,
    model_probs: dict[str, np.ndarray],
    output_dir: Path = FIGURES_DIR,
) -> Path:
    _setup_style()
    output_dir.mkdir(parents=True, exist_ok=True)
    fig, axes = plt.subplots(1, 2, figsize=(12.5, 5.0))

    for name, probs in model_probs.items():
        fpr, tpr, _ = roc_curve(y_test, probs)
        roc_auc = roc_auc_score(y_test, probs)
        axes[0].plot(fpr, tpr, lw=2, label=f"{name} (AUC={roc_auc:.3f})")

        prec, rec, _ = precision_recall_curve(y_test, probs)
        pr_auc = average_precision_score(y_test, probs)
        axes[1].plot(rec, prec, lw=2, label=f"{name} (PR-AUC={pr_auc:.3f})")

    axes[0].plot([0, 1], [0, 1], linestyle="--", color="gray", lw=1)
    axes[0].set_title("ROC Curve Comparison (Test Set)")
    axes[0].set_xlabel("False Positive Rate")
    axes[0].set_ylabel("True Positive Rate (Recall)")
    axes[0].legend(loc="lower right")

    baseline = float(np.mean(y_test))
    axes[1].axhline(baseline, linestyle="--", color="gray", lw=1, label=f"Baseline ({baseline:.2f})")
    axes[1].set_title("Precision-Recall Curve Comparison (Test Set)")
    axes[1].set_xlabel("Recall")
    axes[1].set_ylabel("Precision")
    axes[1].legend(loc="upper right")

    fig.suptitle("Agnal Model Comparison — Synthetic Outcome Benchmark (Not Real-World Validity)", y=1.02)
    path = output_dir / "roc_pr_comparison.png"
    fig.savefig(path)
    plt.close(fig)
    return path


def save_calibration_curves(
    y_test: np.ndarray,
    model_probs: dict[str, np.ndarray],
    model_brier_ece: dict[str, tuple[float, float]],
    output_dir: Path = FIGURES_DIR,
) -> Path:
    _setup_style()
    output_dir.mkdir(parents=True, exist_ok=True)
    fig, ax = plt.subplots(figsize=(7.2, 5.5))
    ax.plot([0, 1], [0, 1], linestyle="--", color="gray", label="Perfect Calibration")

    for name, probs in model_probs.items():
        frac_pos, mean_pred = calibration_curve(y_test, probs, n_bins=10, strategy="uniform")
        brier, ece = model_brier_ece[name]
        ax.plot(mean_pred, frac_pos, marker="o", lw=2, label=f"{name} (Brier={brier:.3f}, ECE={ece:.3f})")

    ax.set_title("Probability Calibration (Reliability Curves — Test Set)")
    ax.set_xlabel("Mean Predicted Probability")
    ax.set_ylabel("Observed Adverse Fraction")
    ax.legend(loc="upper left")
    path = output_dir / "calibration_curves.png"
    fig.savefig(path)
    plt.close(fig)
    return path


def save_subgroup_comparison(
    selected_name: str,
    test_subgroups: dict[str, Any],
    holdout_metrics: dict[str, Any],
    output_dir: Path = FIGURES_DIR,
) -> Path:
    _setup_style()
    output_dir.mkdir(parents=True, exist_ok=True)

    labels = ["Overall (Test)"]
    aucs = [test_subgroups["overall"]["roc_auc"]]
    prs = [test_subgroups["overall"]["pr_auc"]]
    fnrs = [test_subgroups["overall"]["fnr"]]

    for k, m in test_subgroups["by_vehicle_category"].items():
        labels.append(k)
        aucs.append(m["roc_auc"])
        prs.append(m["pr_auc"])
        fnrs.append(m["fnr"])

    for k, m in test_subgroups["by_amendment_category"].items():
        labels.append(k)
        aucs.append(m["roc_auc"])
        prs.append(m["pr_auc"])
        fnrs.append(m["fnr"])

    labels.append("UNSEEN_HOLDOUT")
    aucs.append(holdout_metrics["roc_auc"])
    prs.append(holdout_metrics["pr_auc"])
    fnrs.append(holdout_metrics["fnr"])

    x = np.arange(len(labels))
    width = 0.26
    fig, ax = plt.subplots(figsize=(12.2, 5.2))
    ax.bar(x - width, aucs, width, label="ROC-AUC", color="#1a365d")
    ax.bar(x, prs, width, label="PR-AUC", color="#319795")
    ax.bar(x + width, fnrs, width, label="FNR (Lower Better)", color="#dd6b20")
    ax.set_xticks(x)
    ax.set_xticklabels(labels, rotation=28, ha="right")
    ax.set_ylim(0, 1.0)
    ax.set_title(f"Subgroup Performance — Selected Model: {selected_name}")
    ax.set_ylabel("Metric Value")
    ax.legend(loc="upper right")
    path = output_dir / "subgroup_comparison.png"
    fig.savefig(path)
    plt.close(fig)
    return path


def save_threshold_tradeoff(
    sweep_rows: list[dict[str, float]],
    low_max: float,
    medium_max: float,
    selected_name: str,
    output_dir: Path = FIGURES_DIR,
) -> Path:
    _setup_style()
    output_dir.mkdir(parents=True, exist_ok=True)
    ts = [r["threshold"] for r in sweep_rows]
    fnr = [r["fnr"] for r in sweep_rows]
    prec = [r["precision"] for r in sweep_rows]
    flag = [r["flagged_rate"] for r in sweep_rows]

    fig, ax = plt.subplots(figsize=(8.8, 5.0))
    ax.plot(ts, fnr, lw=2, label="False Negative Rate (FNR)", color="#e53e3e")
    ax.plot(ts, prec, lw=2, label="Precision", color="#2b6cb0")
    ax.plot(ts, flag, lw=2, label="Flagged Rate (Workload)", color="#38a169")
    ax.axvline(low_max, color="#dd6b20", linestyle="--", lw=1.6, label=f"low_max = {low_max:.2f}")
    ax.axvline(medium_max, color="#805ad5", linestyle="--", lw=1.6, label=f"medium_max = {medium_max:.2f}")
    ax.set_title(f"Threshold Trade-off on Validation Set — {selected_name}")
    ax.set_xlabel("Decision Threshold (Calibrated Probability)")
    ax.set_ylabel("Metric Rate")
    ax.set_ylim(0, 1.02)
    ax.legend(loc="best")
    path = output_dir / "threshold_tradeoff.png"
    fig.savefig(path)
    plt.close(fig)
    return path


def save_shap_global_summary(
    top_features: list[dict[str, Any]],
    selected_name: str,
    output_dir: Path = FIGURES_DIR,
) -> Path:
    _setup_style()
    output_dir.mkdir(parents=True, exist_ok=True)
    items = list(reversed(top_features))
    labels = [it["display_name"] for it in items]
    vals = [it["mean_abs_shap"] for it in items]

    fig, ax = plt.subplots(figsize=(9.5, 6.2))
    ax.barh(labels, vals, color="#2b6cb0")
    ax.set_title(f"Top Global Risk-Associated Factors (Mean |SHAP|) — {selected_name}")
    ax.set_xlabel("Mean |SHAP Value| (Model Association, Not Causation)")
    path = output_dir / "shap_global_summary.png"
    fig.savefig(path)
    plt.close(fig)
    return path
