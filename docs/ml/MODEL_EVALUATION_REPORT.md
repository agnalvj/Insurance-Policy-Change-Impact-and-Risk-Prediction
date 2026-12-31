# Model Evaluation & Selection Report — Agnal (v1.0.0)

> **Critical Validity Disclaimer:** All models below were trained and evaluated on **synthetic adverse outcomes** generated from documented Indian motor-insurance scenarios with Gaussian unobserved noise (`σ = 1.05`). Strong or stable metrics here verify leakage-free pipeline engineering, ranking consistency, calibration, and subgroup monitoring — they **do NOT** establish real-world predictive validity or production readiness.

---

## 1. Data Splitting & Leakage Prevention

- **Strategy:** `policy_grouped_chronological_cohort_plus_unseen_template_holdout`
- **Excluded Incomplete (`PENDING`) Rows:** `1,950` (never coerced to `0`)
- **Overlap Checks:** train∩val=`0`, train∩test=`0`, val∩test=`0`, main∩holdout=`0`

| Split | Rows | Policies | Adverse Count | Adverse Rate | Policy Start Range |
| --- | ---: | ---: | ---: | ---: | --- |
| `train` | 4,768 | 2,274 | 1,330 | 27.89% | `2023-01-01` → `2024-10-30` |
| `val` | 1,070 | 525 | 295 | 27.57% | `2024-10-30` → `2025-03-15` |
| `test` | 1,467 | 700 | 391 | 26.65% | `2025-03-16` → `2025-10-02` |
| `holdout_templates` | 848 | 395 | 313 | 36.91% | `2023-01-02` → `2025-10-01` |

## 2. Three-Model Benchmark Comparison (Test Set, Calibrated)

| Model | CV PR-AUC | Val Composite | Best Params | Calibration |
| --- | ---: | ---: | --- | --- |
| **Logistic Regression** | 0.4743 | **0.55585** | `{"C": 0.05, "class_weight": null}` | `platt_sigmoid_on_val` (Brier 0.1862→0.1847) |
| **Random Forest** | 0.4678 | **0.55700** | `{"class_weight": null, "max_depth": 8, "min_samples_leaf": 5, "n_estimators": 400}` | `uncalibrated_raw_better_brier` (Brier 0.1840→0.1840) |
| **XGBoost** | 0.4662 | **0.55766** | `{"colsample_bytree": 0.8, "learning_rate": 0.03, "max_depth": 3, "min_child_weight": 8, "n_estimators": 180, "reg_lambda": 2.0, "subsample": 0.8}` | `platt_sigmoid_on_val` (Brier 0.1843→0.1840) |

| Slice | N | Pos Rate | Precision | Recall | F1 | ROC-AUC | PR-AUC | FNR | Flagged | Brier | ECE |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Logistic Regression | 1,467 | 26.7% | 0.326 | 0.870 | 0.474 | 0.691 | 0.446 | 0.130 | 71.0% | 0.178 | 0.027 |
| Random Forest | 1,467 | 26.7% | 0.311 | 0.898 | 0.463 | 0.695 | 0.432 | 0.102 | 76.8% | 0.178 | 0.018 |
| XGBoost | 1,467 | 26.7% | 0.311 | 0.913 | 0.464 | 0.695 | 0.443 | 0.087 | 78.3% | 0.178 | 0.022 |

### Model Selection Decision
- **Selected Active Model (`v1.0.0`):** **XGBoost**
- **Objective Criterion (strictly on validation set):** `0.55 * val_pr_auc + 0.35 * val_roc_auc + 0.10 * (1 - val_brier)`
- Test and unseen-holdout sets were **never** used for hyperparameter tuning, calibration, threshold selection, or model choice.

![ROC and PR Curves](figures/roc_pr_comparison.png)

![Probability Calibration Curves](figures/calibration_curves.png)

## 3. Subgroup & Unseen-Template Evaluation — XGBoost

Weak subgroup performance is never hidden behind the overall score.

| Slice | N | Pos Rate | Precision | Recall | F1 | ROC-AUC | PR-AUC | FNR | Flagged | Brier | ECE |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Overall (Test) | 1,467 | 26.7% | 0.311 | 0.913 | 0.464 | 0.695 | 0.443 | 0.087 | 78.3% | 0.178 | 0.022 |
| Vehicle: `PRIVATE_CAR` | 641 | 27.0% | 0.314 | 0.942 | 0.471 | 0.722 | 0.475 | 0.058 | 81.0% | 0.175 | 0.037 |
| Vehicle: `TWO_WHEELER` | 826 | 26.4% | 0.308 | 0.890 | 0.458 | 0.673 | 0.415 | 0.110 | 76.3% | 0.180 | 0.014 |
| Category: `VEHICLE_INFO` | 396 | 23.7% | 0.273 | 0.872 | 0.416 | 0.675 | 0.402 | 0.128 | 75.8% | 0.168 | 0.044 |
| Category: `COVERAGE_IDV` | 475 | 24.2% | 0.280 | 0.913 | 0.429 | 0.640 | 0.339 | 0.087 | 79.0% | 0.178 | 0.031 |
| Category: `OWNERSHIP_USAGE` | 308 | 26.6% | 0.309 | 0.915 | 0.462 | 0.698 | 0.439 | 0.085 | 78.9% | 0.178 | 0.025 |
| Category: `CLAIMS_RISK` | 288 | 34.7% | 0.411 | 0.950 | 0.574 | 0.757 | 0.626 | 0.050 | 80.2% | 0.191 | 0.064 |
| **Unseen Holdout Pool** | 848 | 36.9% | 0.419 | 0.923 | 0.576 | 0.698 | 0.543 | 0.077 | 81.4% | 0.211 | 0.058 |
| Holdout: `PRIVATE_CAR` | 371 | 38.5% | 0.424 | 0.930 | 0.582 | 0.688 | 0.569 | 0.070 | 84.6% | 0.216 | 0.060 |
| Holdout: `TWO_WHEELER` | 477 | 35.6% | 0.415 | 0.918 | 0.571 | 0.706 | 0.533 | 0.082 | 78.8% | 0.207 | 0.056 |
| Holdout: `VEHICLE_INFO` | 227 | 37.9% | 0.412 | 0.895 | 0.564 | 0.628 | 0.521 | 0.105 | 82.4% | 0.229 | 0.069 |
| Holdout: `COVERAGE_IDV` | 245 | 29.8% | 0.342 | 0.904 | 0.496 | 0.694 | 0.458 | 0.096 | 78.8% | 0.190 | 0.022 |
| Holdout: `OWNERSHIP_USAGE` | 203 | 38.9% | 0.445 | 0.975 | 0.611 | 0.717 | 0.571 | 0.025 | 85.2% | 0.212 | 0.108 |
| Holdout: `CLAIMS_RISK` | 173 | 43.4% | 0.504 | 0.920 | 0.651 | 0.731 | 0.621 | 0.080 | 79.2% | 0.216 | 0.107 |

- **Worst Test Subgroup ROC-AUC:** `0.6396`
- **Worst Test Subgroup FNR (at `low_max=0.16`):** `0.1277`

![Subgroup Performance](figures/subgroup_comparison.png)

## 4. Confusion Matrix & Three-Tier Threshold Tuning

- **Initial Default Thresholds (tuned on validation set, configurable by Auditor/Manager):** `low_max = 0.16`, `medium_max = 0.39`
- **Binary Operating Point (`prob >= 0.16` — FNR-prioritised):** TN=`284`, FP=`792`, FN=`34`, TP=`357`

### Test Set Queue Distribution (3-Tier Workflow)
| Tier | Count | Share of Volume | Adverse Count | Observed Adverse Rate | Workflow Queue |
| --- | ---: | ---: | ---: | ---: | --- |
| `LOW` | 318 | 21.7% | 34 | 10.69% | Simplified queue (**no auto-approval**) |
| `MEDIUM` | 866 | 59.0% | 219 | 25.29% | Underwriter review |
| `HIGH` | 283 | 19.3% | 138 | 48.76% | Priority underwriter review |

![Threshold Trade-off](figures/threshold_tradeoff.png)

## 5. Explainability (SHAP) — XGBoost

> **Contributing factors reflect statistical associations learned by the ML model and are NOT causal explanations.**

| Rank | Feature | Display Label | Mean \|SHAP\| |
| ---: | --- | --- | ---: |
| 1 | `doc_completeness_ratio` | Supporting Document Completeness Ratio | 0.31444 |
| 2 | `required_docs_count` | Required Supporting Documents Count | 0.10146 |
| 3 | `missing_docs_count` | Missing Supporting Documents Count | 0.08935 |
| 4 | `ncb_claim_conflict_indicator` | NCB / Claim History Conflict Indicator | 0.07770 |
| 5 | `field_change_count` | Number of Fields Changed | 0.06741 |
| 6 | `days_into_policy` | Days Elapsed Into Policy | 0.06276 |
| 7 | `rapid_repeat_amendment_flag` | Rapid Repeat Amendment (<30 days) | 0.06264 |
| 8 | `days_since_last_amendment` | Days Since Previous Amendment | 0.05641 |
| 9 | `days_to_expiry` | Days Remaining to Policy Expiry | 0.05243 |
| 10 | `prior_amendment_count_on_policy` | Prior Amendments on This Policy | 0.05119 |
| 11 | `newly_disclosed_claim_flag` | Newly Disclosed Claim Flag | 0.04477 |
| 12 | `vehicle_age_years` | Vehicle Age (Years) | 0.03655 |
| 13 | `ex_showroom_price_inr` | Ex-Showroom Price (INR) | 0.02857 |
| 14 | `docs_uploaded_count` | Uploaded Supporting Documents Count | 0.02816 |
| 15 | `current_idv_inr` | Current IDV (INR) | 0.02448 |

![Global SHAP Summary](figures/shap_global_summary.png)

### Sample Local Prediction Explanations (Test Set)

- **`AMD-200015`** (`TWO_WHEELER` / `VEHICLE_INFO`) — Predicted: **35.0%**, Actual: `1`  
  - *Risk-increasing associations:* Supporting Document Completeness Ratio (+0.289), IDV Change Magnitude (%) (+0.097), IDV Deviation From GR-8 Expected (+0.091)  
  - *Risk-decreasing associations:* Days Since Previous Amendment (-0.077), Prior Amendments on This Policy (-0.065), NCB / Claim History Conflict Indicator (-0.046)
- **`AMD-200016`** (`TWO_WHEELER` / `COVERAGE_IDV`) — Predicted: **19.5%**, Actual: `0`  
  - *Risk-increasing associations:* Required Supporting Documents Count (+0.072), IDV Change (%) (+0.048), Total Annual Premium (INR) (+0.045)  
  - *Risk-decreasing associations:* Supporting Document Completeness Ratio (-0.343), Missing Supporting Documents Count (-0.100), NCB / Claim History Conflict Indicator (-0.055)
- **`AMD-200017`** (`TWO_WHEELER` / `COVERAGE_IDV`) — Predicted: **35.3%**, Actual: `0`  
  - *Risk-increasing associations:* Supporting Document Completeness Ratio (+0.328), Prior Amendments on This Policy (+0.148), Required Supporting Documents Count (+0.086)  
  - *Risk-decreasing associations:* Days Elapsed Into Policy (-0.055), NCB / Claim History Conflict Indicator (-0.049), Number of Fields Changed (-0.045)

## 6. Model Registry & Reproducibility

- Active bundle: `backend/ml/saved_models/v1.0.0.joblib`
- Candidate archives preserved: `backend/ml/saved_models/v1.0.0-cand-*.joblib`
- Registry index: `backend/ml/registry/registry_index.json`
- Full comparison JSON: `backend/ml/registry/model_comparison_v1.0.0.json`
