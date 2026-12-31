"""Reproducible Milestone 2 ML training, tuning, comparison, SHAP & reporting pipeline.

Compares Logistic Regression, Random Forest, and XGBoost fairly using:
- Policy-grouped 5-fold CV strictly on `train_df` (optimizing PR-AUC).
- Platt probability calibration & threshold tuning strictly on `val_df`.
- Objective model selection strictly on `val_df` (zero peeking at test/holdout).
- Full overall, vehicle-category, amendment-category, and unseen-holdout evaluation.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import xgboost as xgb
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import GridSearchCV, GroupKFold
from sklearn.pipeline import Pipeline

from backend.ml.evaluation.metrics import (
    evaluate_subgroups,
    recommend_risk_thresholds,
    sweep_thresholds,
)
from backend.ml.evaluation.plots import (
    save_calibration_curves,
    save_roc_pr_comparison,
    save_shap_global_summary,
    save_subgroup_comparison,
    save_threshold_tradeoff,
)
from backend.ml.explainability.shap_explainer import (
    ASSOCIATION_DISCLAIMER,
    compute_global_shap_importance,
    explain_prediction_rows,
)
from backend.ml.features.engineer import select_feature_frame
from backend.ml.preprocessing.pipeline import (
    CalibratedRiskModel,
    build_preprocessor,
    get_transformed_feature_names,
)
from backend.ml.preprocessing.splitting import create_policy_time_splits
from backend.ml.registry.model_registry import REGISTRY_DIR, save_model_version

REPO_ROOT = Path(__file__).resolve().parents[3]
DATASET_PATH = REPO_ROOT / "datasets" / "processed" / "unified_amendments_dataset.parquet"
DOCS_ML_DIR = REPO_ROOT / "docs" / "ml"
REPORT_PATH = DOCS_ML_DIR / "MODEL_EVALUATION_REPORT.md"

MODEL_VERSION = "v1.0.0"
RANDOM_STATE = 42


def _build_candidate_specs() -> list[dict[str, Any]]:
    return [
        {
            "key": "logistic_regression",
            "display_name": "Logistic Regression",
            "estimator": LogisticRegression(max_iter=1500, random_state=RANDOM_STATE),
            "param_grid": {
                "clf__C": [0.05, 0.2, 0.5, 1.0, 2.0],
                "clf__class_weight": [None, "balanced"],
            },
        },
        {
            "key": "random_forest",
            "display_name": "Random Forest",
            "estimator": RandomForestClassifier(random_state=RANDOM_STATE, n_jobs=-1),
            "param_grid": {
                "clf__n_estimators": [250, 400],
                "clf__max_depth": [8, 12, 16],
                "clf__min_samples_leaf": [5, 12],
                "clf__class_weight": [None, "balanced_subsample"],
            },
        },
        {
            "key": "xgboost",
            "display_name": "XGBoost",
            "estimator": xgb.XGBClassifier(
                random_state=RANDOM_STATE,
                eval_metric="logloss",
                n_jobs=-1,
                tree_method="hist",
            ),
            "param_grid": {
                "clf__n_estimators": [180, 320],
                "clf__max_depth": [3, 4],
                "clf__learning_rate": [0.03, 0.06],
                "clf__subsample": [0.8],
                "clf__colsample_bytree": [0.8],
                "clf__min_child_weight": [3, 8],
                "clf__reg_lambda": [2.0, 5.0],
            },
        },
    ]


def _val_composite_score(val_overall: dict[str, Any]) -> float:
    """Objective validation selection score balancing PR-AUC, ROC-AUC, and Brier."""
    return (
        0.55 * float(val_overall["pr_auc"])
        + 0.35 * float(val_overall["roc_auc"])
        + 0.10 * (1.0 - float(val_overall["brier_score"]))
    )


def _markdown_metrics_table(rows: list[tuple[str, dict[str, Any]]]) -> list[str]:
    lines = [
        "| Slice | N | Pos Rate | Precision | Recall | F1 | ROC-AUC | PR-AUC | FNR | Flagged | Brier | ECE |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for label, m in rows:
        lines.append(
            f"| {label} | {m['n_samples']:,} | {100.0 * m['positive_rate']:.1f}% | "
            f"{m['precision']:.3f} | {m['recall']:.3f} | {m['f1']:.3f} | "
            f"{m['roc_auc']:.3f} | {m['pr_auc']:.3f} | {m['fnr']:.3f} | "
            f"{100.0 * m['flagged_rate']:.1f}% | {m['brier_score']:.3f} | {m['ece']:.3f} |"
        )
    return lines


def run_training_pipeline() -> dict[str, Any]:
    DOCS_ML_DIR.mkdir(parents=True, exist_ok=True)
    REGISTRY_DIR.mkdir(parents=True, exist_ok=True)

    df = pd.read_parquet(DATASET_PATH)
    splits = create_policy_time_splits(df, train_frac=0.65, val_frac=0.15)

    X_train_raw = select_feature_frame(splits.train)
    y_train = splits.train["adverse_outcome"].to_numpy(dtype=int)
    groups_train = splits.train["policy_id"].to_numpy()

    X_val_raw = select_feature_frame(splits.val)
    y_val = splits.val["adverse_outcome"].to_numpy(dtype=int)

    X_test_raw = select_feature_frame(splits.test)
    y_test = splits.test["adverse_outcome"].to_numpy(dtype=int)

    X_holdout_raw = select_feature_frame(splits.holdout_templates)
    y_holdout = splits.holdout_templates["adverse_outcome"].to_numpy(dtype=int)

    gkf = GroupKFold(n_splits=5)
    specs = _build_candidate_specs()

    trained_models: dict[str, CalibratedRiskModel] = {}
    backgrounds: dict[str, np.ndarray] = {}
    model_results: dict[str, Any] = {}
    test_probs_by_name: dict[str, np.ndarray] = {}
    test_brier_ece: dict[str, tuple[float, float]] = {}

    for spec in specs:
        key = spec["key"]
        display_name = spec["display_name"]
        print(f"Training & tuning {display_name} (5-fold GroupKFold by policy_id)...")

        pipe = Pipeline(
            steps=[
                ("preprocessor", build_preprocessor()),
                ("clf", spec["estimator"]),
            ]
        )
        grid = GridSearchCV(
            estimator=pipe,
            param_grid=spec["param_grid"],
            scoring="average_precision",
            cv=gkf,
            n_jobs=-1,
            refit=True,
        )
        grid.fit(X_train_raw, y_train, groups=groups_train)

        best_pipe: Pipeline = grid.best_estimator_
        fitted_pre: Pipeline = best_pipe.named_steps["preprocessor"]
        fitted_clf = best_pipe.named_steps["clf"]
        feat_names = get_transformed_feature_names(fitted_pre)

        cal_model = CalibratedRiskModel(
            algorithm_name=display_name,
            preprocessor=fitted_pre,
            estimator=fitted_clf,
            feature_names=feat_names,
        )
        cal_info = cal_model.fit_platt_calibrator(X_val_raw, y_val)

        # Background matrix for SHAP LinearExplainer (compact representative subset of train)
        X_train_t = cal_model.transform(X_train_raw)
        rng = np.random.default_rng(RANDOM_STATE)
        bg_idx = rng.choice(len(X_train_t), size=min(150, len(X_train_t)), replace=False)
        bg_transformed = X_train_t[bg_idx]

        # Validation probabilities & threshold recommendation (strictly on val)
        p_val = cal_model.predict_proba(X_val_raw)[:, 1]
        thresh_rec = recommend_risk_thresholds(y_val, p_val, target_min_recall=0.85)
        op_thresh = thresh_rec["binary_operating_threshold"]

        val_subgroups = evaluate_subgroups(
            splits.val, y_val, p_val, threshold=op_thresh,
            low_max=thresh_rec["low_max"], medium_max=thresh_rec["medium_max"],
        )

        # Test & unseen holdout evaluations (strictly read-only evaluation)
        p_test = cal_model.predict_proba(X_test_raw)[:, 1]
        test_subgroups = evaluate_subgroups(
            splits.test, y_test, p_test, threshold=op_thresh,
            low_max=thresh_rec["low_max"], medium_max=thresh_rec["medium_max"],
        )

        p_holdout = cal_model.predict_proba(X_holdout_raw)[:, 1]
        holdout_subgroups = evaluate_subgroups(
            splits.holdout_templates, y_holdout, p_holdout, threshold=op_thresh,
            low_max=thresh_rec["low_max"], medium_max=thresh_rec["medium_max"],
        )

        val_score = round(_val_composite_score(val_subgroups["overall"]), 5)
        clean_params = {k.replace("clf__", ""): v for k, v in grid.best_params_.items()}

        trained_models[key] = cal_model
        backgrounds[key] = bg_transformed
        test_probs_by_name[display_name] = p_test
        test_brier_ece[display_name] = (
            float(test_subgroups["overall"]["brier_score"]),
            float(test_subgroups["overall"]["ece"]),
        )
        model_results[key] = {
            "key": key,
            "display_name": display_name,
            "cv_best_pr_auc": round(float(grid.best_score_), 4),
            "best_params": clean_params,
            "calibration": cal_info,
            "recommended_thresholds": thresh_rec,
            "val_composite_score": val_score,
            "validation": val_subgroups,
            "test": test_subgroups,
            "holdout_templates": holdout_subgroups,
            "val_threshold_sweep": sweep_thresholds(y_val, p_val),
        }

        print(
            f"  CV PR-AUC={grid.best_score_:.4f} | "
            f"Val PR-AUC={val_subgroups['overall']['pr_auc']:.4f} ROC-AUC={val_subgroups['overall']['roc_auc']:.4f} "
            f"Brier={val_subgroups['overall']['brier_score']:.4f} | "
            f"Test ROC-AUC={test_subgroups['overall']['roc_auc']:.4f} PR-AUC={test_subgroups['overall']['pr_auc']:.4f} | "
            f"Holdout ROC-AUC={holdout_subgroups['overall']['roc_auc']:.4f}"
        )

    # Objective selection strictly by validation composite score
    winner_key = max(model_results, key=lambda k: model_results[k]["val_composite_score"])
    winner = model_results[winner_key]
    winner_name = winner["display_name"]
    winner_model = trained_models[winner_key]
    winner_bg = backgrounds[winner_key]
    print(f"\nSelected ACTIVE model (by val composite score): {winner_name} ({winner['val_composite_score']:.5f})")

    # Global & sample local SHAP explanations for selected winning model
    global_shap = compute_global_shap_importance(
        winner_model, X_test_raw, winner_bg, max_rows=600, top_k=15
    )
    sample_local_shap = explain_prediction_rows(
        winner_model, X_test_raw.iloc[:3], winner_bg, top_k=4
    )
    sample_probs = winner_model.predict_proba(X_test_raw.iloc[:3])[:, 1]
    sample_examples = []
    for i in range(3):
        sample_examples.append(
            {
                "amendment_id": str(splits.test.iloc[i]["amendment_id"]),
                "vehicle_category": str(splits.test.iloc[i]["vehicle_category"]),
                "amendment_category": str(splits.test.iloc[i]["amendment_category"]),
                "predicted_probability_pct": round(float(sample_probs[i]) * 100.0, 2),
                "actual_adverse_outcome": int(splits.test.iloc[i]["adverse_outcome"]),
                **sample_local_shap[i],
            }
        )

    # Generate all 5 figures
    save_roc_pr_comparison(y_test, test_probs_by_name)
    save_calibration_curves(y_test, test_probs_by_name, test_brier_ece)
    save_subgroup_comparison(winner_name, winner["test"], winner["holdout_templates"]["overall"])
    save_threshold_tradeoff(
        winner["val_threshold_sweep"],
        low_max=winner["recommended_thresholds"]["low_max"],
        medium_max=winner["recommended_thresholds"]["medium_max"],
        selected_name=winner_name,
    )
    save_shap_global_summary(global_shap, winner_name)

    # Persist all candidate models (runners-up ARCHIVED, winner ACTIVE as v1.0.0)
    for key, res in model_results.items():
        is_winner = key == winner_key
        ver = MODEL_VERSION if is_winner else f"{MODEL_VERSION}-cand-{key}"
        meta = {
            "status": "ACTIVE" if is_winner else "ARCHIVED",
            "split_metadata": splits.split_metadata,
            "best_params": res["best_params"],
            "cv_best_pr_auc": res["cv_best_pr_auc"],
            "calibration": res["calibration"],
            "default_thresholds": {
                "low_max": res["recommended_thresholds"]["low_max"],
                "medium_max": res["recommended_thresholds"]["medium_max"],
            },
            "val_composite_score": res["val_composite_score"],
            "metrics": {
                "validation": res["validation"],
                "test": res["test"],
                "holdout_templates": res["holdout_templates"],
            },
            "global_shap_top_features": global_shap if is_winner else None,
            "validity_disclaimer": (
                "Trained and evaluated on synthetic Indian motor-insurance amendment outcomes. "
                "Does NOT establish real-world predictive validity."
            ),
        }
        save_model_version(
            version=ver,
            model=trained_models[key],
            background_transformed=backgrounds[key],
            metadata=meta,
            set_active=is_winner,
        )

    # Save full side-by-side comparison JSON
    comparison_payload = {
        "model_version": MODEL_VERSION,
        "selected_model_key": winner_key,
        "selected_model_name": winner_name,
        "selection_criterion": "0.55 * val_pr_auc + 0.35 * val_roc_auc + 0.10 * (1 - val_brier)",
        "split_metadata": splits.split_metadata,
        "models": model_results,
        "global_shap_top_features": global_shap,
        "sample_local_explanations": sample_examples,
        "explanation_disclaimer": ASSOCIATION_DISCLAIMER,
    }
    comp_path = REGISTRY_DIR / f"model_comparison_{MODEL_VERSION}.json"
    with comp_path.open("w", encoding="utf-8") as f:
        json.dump(comparison_payload, f, indent=2)

    # Write comprehensive Markdown evaluation report
    _write_evaluation_report(comparison_payload, winner)
    return comparison_payload


def _write_evaluation_report(payload: dict[str, Any], winner: dict[str, Any]) -> None:
    sm = payload["split_metadata"]
    sp = sm["splits"]
    th = winner["recommended_thresholds"]
    cm = winner["test"]["overall"]["confusion_matrix"]

    lines = [
        f"# Model Evaluation & Selection Report — Agnal ({payload['model_version']})",
        "",
        "> **Critical Validity Disclaimer:** All models below were trained and evaluated on **synthetic adverse outcomes** generated from documented Indian motor-insurance scenarios with Gaussian unobserved noise (`σ = 1.05`). Strong or stable metrics here verify leakage-free pipeline engineering, ranking consistency, calibration, and subgroup monitoring — they **do NOT** establish real-world predictive validity or production readiness.",
        "",
        "---",
        "",
        "## 1. Data Splitting & Leakage Prevention",
        "",
        f"- **Strategy:** `{sm['strategy']}`",
        f"- **Excluded Incomplete (`PENDING`) Rows:** `{sm['excluded_pending_rows']:,}` (never coerced to `0`)",
        "- **Overlap Checks:** train∩val=`0`, train∩test=`0`, val∩test=`0`, main∩holdout=`0`",
        "",
        "| Split | Rows | Policies | Adverse Count | Adverse Rate | Policy Start Range |",
        "| --- | ---: | ---: | ---: | ---: | --- |",
    ]
    for k in ("train", "val", "test", "holdout_templates"):
        s = sp[k]
        lines.append(
            f"| `{k}` | {s['rows']:,} | {s['policies']:,} | {s['adverse_count']:,} | "
            f"{100.0 * s['adverse_rate']:.2f}% | `{s['policy_start_min']}` → `{s['policy_start_max']}` |"
        )

    lines.extend([
        "",
        "## 2. Three-Model Benchmark Comparison (Test Set, Calibrated)",
        "",
        "| Model | CV PR-AUC | Val Composite | Best Params | Calibration |",
        "| --- | ---: | ---: | --- | --- |",
    ])
    for key in ("logistic_regression", "random_forest", "xgboost"):
        m = payload["models"][key]
        lines.append(
            f"| **{m['display_name']}** | {m['cv_best_pr_auc']:.4f} | **{m['val_composite_score']:.5f}** | "
            f"`{json.dumps(m['best_params'])}` | `{m['calibration']['method']}` (Brier {m['calibration']['val_brier_before']:.4f}→{m['calibration']['val_brier_after']:.4f}) |"
        )

    lines.append("")
    lines.extend(
        _markdown_metrics_table(
            [(payload["models"][k]["display_name"], payload["models"][k]["test"]["overall"]) for k in ("logistic_regression", "random_forest", "xgboost")]
        )
    )

    lines.extend([
        "",
        "### Model Selection Decision",
        f"- **Selected Active Model (`{payload['model_version']}`):** **{payload['selected_model_name']}**",
        f"- **Objective Criterion (strictly on validation set):** `{payload['selection_criterion']}`",
        "- Test and unseen-holdout sets were **never** used for hyperparameter tuning, calibration, threshold selection, or model choice.",
        "",
        "![ROC and PR Curves](figures/roc_pr_comparison.png)",
        "",
        "![Probability Calibration Curves](figures/calibration_curves.png)",
        "",
        f"## 3. Subgroup & Unseen-Template Evaluation — {payload['selected_model_name']}",
        "",
        "Weak subgroup performance is never hidden behind the overall score.",
        "",
    ])

    sub_rows = [("Overall (Test)", winner["test"]["overall"])]
    for k, m in winner["test"]["by_vehicle_category"].items():
        sub_rows.append((f"Vehicle: `{k}`", m))
    for k, m in winner["test"]["by_amendment_category"].items():
        sub_rows.append((f"Category: `{k}`", m))
    sub_rows.append(("**Unseen Holdout Pool**", winner["holdout_templates"]["overall"]))
    for k, m in winner["holdout_templates"]["by_vehicle_category"].items():
        sub_rows.append((f"Holdout: `{k}`", m))
    for k, m in winner["holdout_templates"]["by_amendment_category"].items():
        sub_rows.append((f"Holdout: `{k}`", m))

    lines.extend(_markdown_metrics_table(sub_rows))
    lines.extend([
        "",
        f"- **Worst Test Subgroup ROC-AUC:** `{winner['test']['worst_subgroup_roc_auc']:.4f}`",
        f"- **Worst Test Subgroup FNR (at `low_max={th['low_max']:.2f}`):** `{winner['test']['worst_subgroup_fnr']:.4f}`",
        "",
        "![Subgroup Performance](figures/subgroup_comparison.png)",
        "",
        "## 4. Confusion Matrix & Three-Tier Threshold Tuning",
        "",
        f"- **Initial Default Thresholds (tuned on validation set, configurable by Auditor/Manager):** `low_max = {th['low_max']:.2f}`, `medium_max = {th['medium_max']:.2f}`",
        f"- **Binary Operating Point (`prob >= {th['low_max']:.2f}` — FNR-prioritised):** TN=`{cm['tn']}`, FP=`{cm['fp']}`, FN=`{cm['fn']}`, TP=`{cm['tp']}`",
        "",
        "### Test Set Queue Distribution (3-Tier Workflow)",
        "| Tier | Count | Share of Volume | Adverse Count | Observed Adverse Rate | Workflow Queue |",
        "| --- | ---: | ---: | ---: | ---: | --- |",
    ])
    tier_desc = {
        "LOW": "Simplified queue (**no auto-approval**)",
        "MEDIUM": "Underwriter review",
        "HIGH": "Priority underwriter review",
    }
    for tier in ("LOW", "MEDIUM", "HIGH"):
        t = winner["test"]["three_tier_distribution"][tier]
        lines.append(
            f"| `{tier}` | {t['count']:,} | {100.0 * t['volume_share']:.1f}% | "
            f"{t['adverse_count']:,} | {100.0 * t['observed_adverse_rate']:.2f}% | {tier_desc[tier]} |"
        )

    lines.extend([
        "",
        "![Threshold Trade-off](figures/threshold_tradeoff.png)",
        "",
        f"## 5. Explainability (SHAP) — {payload['selected_model_name']}",
        "",
        f"> **{payload['explanation_disclaimer']}**",
        "",
        "| Rank | Feature | Display Label | Mean \\|SHAP\\| |",
        "| ---: | --- | --- | ---: |",
    ])
    for idx, feat in enumerate(payload["global_shap_top_features"], start=1):
        lines.append(f"| {idx} | `{feat['feature']}` | {feat['display_name']} | {feat['mean_abs_shap']:.5f} |")

    lines.extend([
        "",
        "![Global SHAP Summary](figures/shap_global_summary.png)",
        "",
        "### Sample Local Prediction Explanations (Test Set)",
        "",
    ])
    for ex in payload["sample_local_explanations"]:
        inc = ", ".join(f"{f['display_name']} ({f['shap_value']:+.3f})" for f in ex["risk_increasing_factors"][:3]) or "None"
        dec = ", ".join(f"{f['display_name']} ({f['shap_value']:+.3f})" for f in ex["risk_decreasing_factors"][:3]) or "None"
        lines.append(
            f"- **`{ex['amendment_id']}`** (`{ex['vehicle_category']}` / `{ex['amendment_category']}`) — "
            f"Predicted: **{ex['predicted_probability_pct']:.1f}%**, Actual: `{ex['actual_adverse_outcome']}`  \n"
            f"  - *Risk-increasing associations:* {inc}  \n"
            f"  - *Risk-decreasing associations:* {dec}"
        )

    lines.extend([
        "",
        "## 6. Model Registry & Reproducibility",
        "",
        f"- Active bundle: `backend/ml/saved_models/{payload['model_version']}.joblib`",
        f"- Candidate archives preserved: `backend/ml/saved_models/{payload['model_version']}-cand-*.joblib`",
        "- Registry index: `backend/ml/registry/registry_index.json`",
        f"- Full comparison JSON: `backend/ml/registry/model_comparison_{payload['model_version']}.json`",
        "",
    ])

    REPORT_PATH.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    payload = run_training_pipeline()
    mv = payload["model_version"]
    print(f"\nReport written to: {REPORT_PATH}")
    print(f"Comparison JSON saved to: {REGISTRY_DIR / f'model_comparison_{mv}.json'}")


if __name__ == "__main__":
    main()
