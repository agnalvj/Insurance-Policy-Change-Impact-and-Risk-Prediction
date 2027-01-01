# PROJECT DOCUMENTATION

**Project Name:** Insurance Policy Change Impact and Risk Prediction  
**Target Market:** India (Private Cars & Two-Wheelers)  
**Document Role:** Central Source of Truth  
**Current Milestone:** Milestone 5 — Integration & Testing (**Completed — Full MVP Verified on Live PostgreSQL 17.5**)  
**Implementation Status:** All six milestones (0–5) are complete and verified (`27/27` data checks, `20/20` pytest tests, **`9/9` live PostgreSQL 17.5 API+E2E tests**, `10/10` native `jsonb` columns, `ruff` E/F clean, `tsc` + `vite build` clean, and live full-stack HTTP smoke test passed).

---

## 1. Project Purpose

This application is a full-stack Machine Learning system for Indian motor insurance that predicts the probability of an **adverse outcome** resulting from a proposed mid-term policy amendment (endorsement).

Throughout a motor insurance policy lifecycle, policyholders request changes to vehicle details, coverage/IDV, ownership/usage, and claims-related disclosures. Some amendments introduce inconsistency, coverage conflict, underwriting error, or downstream claim dispute risk. This system helps insurers:

1. Estimate adverse-outcome risk using a **trained ML model** (core of the project — never an LLM or hardcoded score).
2. Detect mandatory rule violations and potential coverage conflicts via a **separate deterministic business-rules engine**.
3. Surface model-associated increasing/decreasing risk factors via **SHAP explainability**.
4. Generate structured, actionable recommendations and route amendments into risk-based human review queues.
5. Maintain immutable amendment versions, risk assessment history, manual PDF attachments, and audit records.

---

## 2. Business Requirements & Scope

### In Scope (MVP)
- **Market:** India.
- **Vehicle Categories:**
  - Private Cars.
  - Two-Wheelers (motorcycles and scooters).
- **Four Amendment Categories:**
  1. **Vehicle Information Changes:** Registration details (RTO/number format), make/model/variant, cubic capacity/fuel/body specs, vehicle age, manufacturing year, and chassis/engine metadata.
  2. **Coverage & IDV Changes:** Insured Declared Value (IDV), Own Damage (OD), Third-Party (TP), Comprehensive/package conversion, add-ons (e.g., Zero Depreciation, Engine Protect, RSA, Return to Invoice), voluntary deductibles, and No Claim Bonus (NCB) changes where applicable.
  3. **Ownership & Usage Changes:** Ownership transfer, registered owner updates, private/personal usage changes (e.g., commuting pattern, personal-only declaration updates, city/RTO relocation).
  4. **Claims & Risk-Related Information:** Previous claims history corrections, newly disclosed claims, NCB recovery/disclosure mismatches, and risk-relevant declarations.
- **Terminology:** Indian motor insurance domain conventions (IRDAI, IDV, OD, TP, Comprehensive, NCB, IMT add-ons, RTO, RC transfer).
- **User Roles (3 roles, no public self-registration, no separate Admin role in MVP):**
  - `Policy Administrator`
  - `Underwriter`
  - `Auditor / Manager`

### Out of Scope (MVP)
- Commercial vehicles.
- OCR, AI-based PDF parsing, automatic document analysis, or form auto-population.
- Automatic approval of amendments (including Low-risk amendments).
- LLM-generated or hardcoded risk scores.
- Automatic retraining triggered immediately when an outcome is recorded.
- Production deployment claiming real-world actuarial validation.

---

## 3. Architecture Overview

Detailed diagrams and component flows live in [docs/architecture/SYSTEM_ARCHITECTURE.md](docs/architecture/SYSTEM_ARCHITECTURE.md).

- **Modular monolith backend:** FastAPI (`api` → `services` → `repositories` → `models`).
- **Decoupled offline ML pipeline:** `backend/ml/` (data, preprocessing, features, training, evaluation, explainability, registry, saved_models).
- **Single-page frontend:** React + TypeScript + Tailwind CSS (Vite) with one shared role-based dashboard shell.
- **Primary database:** PostgreSQL.
- **Document storage:** Local filesystem (`storage/documents/`) with strict validation and metadata in PostgreSQL.

---

## 4. Technology Stack

| Layer | Technology | Status in Environment |
| --- | --- | --- |
| Frontend | React, TypeScript, Tailwind CSS (Vite) | Node `v22.15.1` / npm `10.9.2` available; scaffold in Milestone 4 |
| Backend | Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2.0 | Python `3.12.8` & `backend/.venv` ready; FastAPI `0.170.4`, Pydantic `2.14.4`, SQLAlchemy `2.1.10` installed |
| Database | PostgreSQL (with Alembic migrations, `psycopg`) | `alembic 1.20.1` & `psycopg 3.3.11` installed in venv; **PostgreSQL server must be installed locally before Milestone 3** |
| ML | pandas, NumPy, scikit-learn, XGBoost, SHAP, Joblib | Installed in `backend/.venv`: `pandas 2.3.3`, `numpy 2.6.0`, `scikit-learn 1.10.0`, `xgboost 3.5.0`, `shap 0.54.1`, `matplotlib 3.11.2`, `seaborn 0.13.2` |
| Auth & Security | JWT (`PyJWT`), bcrypt/argon2 password hashing, RBAC | `PyJWT 2.15.1` & `bcrypt 5.1.0` installed; auth routes planned for Milestone 3 |
| Testing | pytest, httpx | `pytest 9.2.0` & `httpx 0.29.0` installed; 5 data-engineering tests passing |
| Dev Tooling | VS Code, Google Antigravity, Git `2.55.0` | Available |

---

## 5. Database Design (PostgreSQL-First SQLAlchemy 2.0)

*Status: **Implemented (Milestone 3)** in [backend/app/models/entities.py](backend/app/models/entities.py) and [0001_initial_schema.py](backend/alembic/versions/0001_initial_schema.py) — all 13 tables + `alembic_version` verified via `alembic upgrade head` on SQLite scratch harness. Live PostgreSQL server verification awaits local PostgreSQL installation.*

| Table | Purpose | Key Constraints / Notes |
| --- | --- | --- |
| `users` | Accounts for Policy Admin, Underwriter, Auditor/Manager | Unique email; password hash only (never plain text); `role` enum; `is_active` |
| `password_reset_tokens` | Single-use expiring password reset tokens | Hashed token, `expires_at`, `used_at` |
| `policies` | Core motor policy records | Unique `policy_number`; `vehicle_category` (`PRIVATE_CAR` \| `TWO_WHEELER`); policy period, IDV, OD/TP/Comprehensive, NCB, RTO/zone, `data_provenance` |
| `amendments` | Logical amendment header attached to a policy | Links `policy_id`, `category`, `current_version_id`, `workflow_status`, `assigned_underwriter_id` |
| `amendment_versions` | **Append-only** immutable snapshots of every amendment submission/correction | Unique `(amendment_id, version_number)`; full payload snapshot JSONB; `submitted_by`, `created_at` |
| `risk_assessments` | **Append-only** ML predictions tied to an exact `amendment_version_id` | `assessment_stage` (`PRELIMINARY` \| `FINAL`), `risk_probability` (0–1), `risk_tier` (`LOW` \| `MEDIUM` \| `HIGH`), `shap_attributions` JSONB, `recommendations` JSONB, `model_version`, `threshold_config_id`, `predicted_at` |
| `rule_evaluations` | Deterministic business-rule & conflict check results per version | `rule_code`, `severity` (`MANDATORY` \| `WARNING`), `passed`, `message`, `details` JSONB |
| `outcome_records` | Outcome observation & maturity tracking | `amendment_effective_date`, `policy_expiry_date`, `observation_end_date`, `outcome_status` (`PENDING` \| `ADVERSE` \| `NO_ADVERSE`), `adverse_outcome` (`NULL` when pending, `0`/`1` when resolved), granular flags (`claim_dispute_flag`, `amendment_rejection_reversal_flag`, `material_admin_inconsistency_flag`), `outcome_recorded_at`, `is_late_reported` |
| `amendment_documents` | Metadata for uploaded supporting PDFs | Tied to `amendment_version_id`; UUID server storage path, original filename, MIME, byte size, SHA-256 checksum, `uploaded_by` |
| `underwriter_reviews` | Human decisions and comments | `decision` (`APPROVED` \| `REJECTED` \| `INFO_REQUESTED`), comments, `reviewer_id`, `amendment_version_id`, timestamp |
| `risk_threshold_configs` | Versioned Low/Medium/High threshold configurations | `low_max`, `medium_max` (`0 < low_max < medium_max < 1`), `updated_by`, `reason`, `is_active`, `created_at` |
| `model_registry` | Metadata for trained candidate, active, and archived ML models | `model_version`, `algorithm`, artifact path, overall + subgroup metrics JSONB, `status` (`CANDIDATE` \| `ACTIVE` \| `ARCHIVED` \| `REJECTED`), `approved_by`, `approved_at` |
| `audit_logs` | **Append-only** audit trail | `actor_user_id`, `actor_role`, `action`, `entity_type`, `entity_id`, `before_state` JSONB, `after_state` JSONB, `created_at` |

**Immutability Rule:** `amendment_versions`, `risk_assessments`, `rule_evaluations`, `underwriter_reviews`, and `audit_logs` are strictly append-only. Corrections create new rows and never overwrite history.

---

## 6. Data Strategy & Sources

*Status: **Completed (Milestone 1)** — Full research, source limitations, and assumptions documented in [docs/data/DATA_SOURCES_AND_ASSUMPTIONS.md](docs/data/DATA_SOURCES_AND_ASSUMPTIONS.md); empirical EDA in [docs/data/EDA_REPORT.md](docs/data/EDA_REPORT.md).*

### Source Hierarchy
1. **Official sources (`backend/ml/data/reference/`, exported to `datasets/external/`):** India Motor Tariff GR-8 IDV depreciation (`<=5y`), GR-27 NCB slabs, GR-17 14-day ownership transfer rule, MoRTH 1-year base TP rates + 18% GST, Zone A (8 metros) vs Zone B city list, and voluntary deductible structure.
2. **Market sources investigated:** Kaggle (`Car Insurance Claim Prediction`, `Motor Insurance Dataset`, `Motor Insurance Premium Data India`, Indian car/bike price datasets) and Hugging Face (`shambhuraje/Indian-Motorcycle-Pricing-and-Buyer-Behavior`, `Turtlemint-India/motor-insurance-embeddings`).
3. **Documented assumptions:** Post-5-year depreciation curve, OD base rates, Zone A OD multiplier (`1.12`), EV TP bracket mapping, latent probabilistic outcome model (`σ = 1.05` unobserved noise), and 4 held-out unseen scenario templates.

### Transparency on Public Dataset Limitations
No publicly available Indian motor-insurance dataset contains **historical mid-term policy amendments linked to verified downstream adverse outcomes** over a matured observation window. Therefore, policies, amendment histories, and outcomes are generated synthetically on top of official Tier 1 regulatory schedules and a market-representative 44-vehicle Indian catalog (`derived`).

### Generated Dataset Summary (Seed `42`, Cutoff `2026-12-30`, Lag `90` days)
- **Policies:** `4,800` (`480` isolated to unseen holdout templates; `0` `policy_id` overlap with main pool).
- **Amendment Version Rows:** `10,103` (`9,109` unique amendments, `994` v2 resubmissions, mean `2.10` rows/policy).
- **Matured Outcomes:** `8,153` (80.7%) — `2,329` `ADVERSE` (**28.57%**) and `5,824` `NO_ADVERSE`.
- **Censored Outcomes (`PENDING`, target strictly `NULL`):** `1,950` (19.3%).
- **Late-Reported Adverse Outcomes:** `319` (recorded within 90-day post-expiry lag).
- **Validation & Tests:** `27/27` checks passed in `validate_data.py`; `5/5` tests passed in `backend/tests/test_data_engineering.py`; max univariate `|r|` with target is `0.2348` (`doc_completeness_ratio`), far below the `0.70` anti-shortcut threshold.

### Provenance Tagging
Every record carries `data_provenance` ∈ {`public`, `derived`, `synthetic`}.

---

## 7. Unified Dataset Schema & Synthetic-Data Assumptions

*Status: **Implemented & Validated (Milestone 1)** in [backend/ml/data/schema.py](backend/ml/data/schema.py) and [docs/data/DATA_SOURCES_AND_ASSUMPTIONS.md](docs/data/DATA_SOURCES_AND_ASSUMPTIONS.md).*

### Logical Entities
- **Policy Snapshot (pre-amendment):** `policy_id`, `vehicle_category` (`PRIVATE_CAR` / `TWO_WHEELER`), `make`, `model`, `variant`, `fuel_type`, `cubic_capacity`, `vehicle_age_years`, `rto_state`, `rto_zone`, `policy_type` (`OD_ONLY` / `TP_ONLY` / `COMPREHENSIVE`), `policy_start_date`, `policy_expiry_date`, `ex_showroom_price_inr`, `current_idv_inr`, `current_ncb_pct`, `current_deductible_inr`, `addon_count`, `prior_claim_count`, `prior_amendment_count`, `data_provenance`.
- **Amendment Request:** `amendment_id`, `version_number`, `amendment_category` (`VEHICLE_INFO` / `COVERAGE_IDV` / `OWNERSHIP_USAGE` / `CLAIMS_RISK`), `amendment_effective_date`, `days_into_policy`, `days_to_expiry`, before/after deltas (e.g., `idv_change_pct`, `ncb_change_pct`, `coverage_upgrade_flag`, `coverage_downgrade_flag`, `ownership_transfer_flag`, `newly_disclosed_claim_flag`, `registration_state_change_flag`, `vehicle_spec_mismatch_delta`, `supporting_doc_attached_flag`, `amendment_submission_channel`), `scenario_template_id` (used **only** for split/holdout verification — **never** fed as a model feature!).
- **Outcome Record:** `observation_end_date`, `outcome_status`, `adverse_outcome`, `claim_dispute_flag`, `amendment_rejection_reversal_flag`, `material_admin_inconsistency_flag`, `outcome_recorded_date`, `is_late_reported`.

### Planned Realism Rules (Verified in Milestone 1)
- IDV aligned to vehicle age and ex-showroom price via documented depreciation slabs (Indian Motor Tariff GR-8 baseline for vehicles up to 5 years, plus documented assumption for >5 years).
- Policy period durations realistic (1-year annual OD/comprehensive, multi-year TP where applicable for new vehicles).
- Premium relationships plausible for Indian private cars vs two-wheelers (fuel, CC, IDV, zone, NCB).
- NCB slabs limited to valid Indian schedule values (`0%`, `20%`, `25%`, `35%`, `45%`, `50%`) and consistent with claim history unless representing an intentional discrepancy/amendment scenario.
- Amendment dates strictly within valid policy periods (`policy_start_date <= amendment_effective_date <= policy_expiry_date`).
- No arbitrary uniform random labels, no overly clean deterministic shortcuts, and controlled edge cases with realistic noise.
- Documented scenario templates with a subset **held out completely** from training/tuning to test generalisation beyond seen templates.

---

## 8. ML Methodology

*Status: **Completed (Milestone 2)** — Full benchmark, calibration, subgroup tables, and SHAP report live in [docs/ml/MODEL_EVALUATION_REPORT.md](docs/ml/MODEL_EVALUATION_REPORT.md).*

### Implemented Split Strategy (`backend/ml/preprocessing/splitting.py`)
- Excluded `1,950` incomplete (`PENDING`) rows (never coerced to `0`).
- Policy-grouped chronological cohort split on main pool:
  - `train`: `4,768` rows (`2,274` policies, `27.89%` adverse, start `2023-01-01` → `2024-10-30`)
  - `val`: `1,070` rows (`525` policies, `27.57%` adverse, start `2024-10-30` → `2025-03-15`)
  - `test`: `1,467` rows (`700` policies, `26.65%` adverse, start `2025-03-16` → `2025-10-02`)
  - `holdout_templates`: `848` rows (`395` isolated policies, `36.91%` adverse, 4 unseen templates)
- Verified `0` `policy_id` overlap across every split pair.

### Benchmark Results (Calibrated Test Set, `v1.0.0`)
| Model | CV PR-AUC | Val Composite | Test ROC-AUC | Test PR-AUC | Test Brier | Test ECE | Holdout ROC-AUC |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Logistic Regression | 0.4743 | 0.55585 | 0.691 | 0.446 | 0.178 | 0.027 | 0.690 |
| Random Forest | 0.4678 | 0.55700 | 0.695 | 0.432 | 0.178 | 0.018 | 0.699 |
| **XGBoost (Selected `ACTIVE`)** | 0.4662 | **0.55766** | **0.695** | **0.443** | **0.178** | **0.022** | **0.698** |

- **Selection rule (strictly on validation set):** `0.55 * val_pr_auc + 0.35 * val_roc_auc + 0.10 * (1 - val_brier)`.
- **Initial default thresholds (validation-tuned):** `low_max = 0.16`, `medium_max = 0.39`.
  - Test queue separation: `LOW` 21.7% (`10.69%` adverse) | `MEDIUM` 59.0% (`25.29%` adverse) | `HIGH` 19.3% (`48.76%` adverse).
  - Test operating point (`prob >= 0.16`): Recall `0.913`, FNR `0.087`, Precision `0.311`, Flagged `78.3%`, CM TN=`284`, FP=`792`, FN=`34`, TP=`357`.
- **Weakest test subgroups (surfaced explicitly):** `COVERAGE_IDV` (ROC-AUC `0.640`, PR-AUC `0.339`), `TWO_WHEELER` (ROC-AUC `0.673`), and `Holdout: VEHICLE_INFO` (ROC-AUC `0.628`).
- **Artifacts:** Active `backend/ml/saved_models/v1.0.0.joblib` + archived runner-ups + `backend/ml/registry/registry_index.json` + `model_comparison_v1.0.0.json`.

### Problem Formulation
- **Task:** Unified supervised binary classification across both vehicle categories and all four amendment categories.
- **Target:** `adverse_outcome` ∈ `{0, 1}`.
  - `1` = At least one of: claim dispute attributable to the amendment, amendment rejection/reversal meeting adverse criteria, or material administrative inconsistency requiring correction.
  - `0` = Matured observation window completed with none of the above.
  - `NULL` (`Pending`) = Observation window incomplete — **excluded** from training and binary evaluation.

### Outcome Observation Window
- `observation_end_date = policy_expiry_date + reporting_lag_days` (default `90` days, configurable).
- Amendments whose `observation_end_date` has not elapsed at the data cut-off date have `outcome_status = PENDING` and are **never coerced to `0`**.
- Late-reported disputes arriving after initial close are supported via `is_late_reported = true` and timestamped updates.

### Candidate Algorithms (All Three Compared)
1. **Logistic Regression** (interpretable linear baseline, scaled numeric + one-hot categorical features).
2. **Random Forest Classifier** (bagged non-linear ensemble).
3. **XGBoost Classifier** (gradient-boosted trees).

No algorithm is assumed best ahead of evaluation.

### Splitting & Leakage Prevention
- **Policy-level grouping:** All amendments/versions of a `policy_id` reside in exactly one split.
- **Time-based split:** Train on earlier amendment periods, validate on subsequent period, test on latest matured period.
- **Unseen scenario template holdout:** Separate test set containing scenario templates completely excluded from training and validation.
- **Feature hygiene:**
  - Fit all imputers, scalers, encoders, and calibrators strictly on training folds/splits.
  - Exclude future/post-amendment information (`outcome_*`, underwriter final decisions, post-amendment claim timestamps, `scenario_template_id`, `data_provenance` metadata unless explicitly justified).
  - Run automated leakage checks in Milestone 2 tests.

---

## 9. Feature Engineering

*Status: **Completed (Milestone 2)** — Implemented in [backend/ml/features/engineer.py](backend/ml/features/engineer.py) (`AmendmentFeatureEngineer`, adding 14 domain-grounded features on top of `CANDIDATE_FEATURE_COLUMNS` and enforcing `LEAKAGE_FORBIDDEN_COLUMNS` rejection).*

Planned feature families (available strictly at prediction time):
- **Policy & Vehicle Baseline:** `vehicle_category`, `vehicle_age_years`, `fuel_type`, `cubic_capacity`, `rto_zone`, `policy_type`, `current_idv_inr`, `idv_to_expected_ratio`, `current_ncb_pct`, `prior_claim_count`, `prior_amendment_count`.
- **Amendment Timing & Context:** `amendment_category`, `days_into_policy`, `days_to_expiry`, `fraction_of_policy_elapsed`, `is_near_expiry_flag`, `days_since_last_amendment`.
- **Change Magnitudes & Flags:** `idv_change_abs`, `idv_change_pct`, `ncb_change_delta`, `deductible_change_pct`, `addon_added_count`, `addon_removed_count`, `coverage_tier_changed`, `ownership_transfer_flag`, `rto_zone_changed_flag`, `vehicle_spec_changed_flag`, `newly_disclosed_claim_flag`, `ncb_claim_conflict_indicator` (objective data comparison only — rule verdict itself stays separate in the rules engine).
- **Documentation & Submission Context:** `required_docs_count`, `docs_uploaded_count`, `field_change_count`, `version_number` (carefully audited for shortcut leakage).

---

## 10. Training, Evaluation & Model Selection

*Status: Pending — Milestone 2.*

### Metrics (Overall + Subgroup Breakdowns)
- **Classification:** Precision, Recall, F1-score, Confusion Matrix, **False Negative Rate (FNR)** (key priority alongside monitoring False Positives / underwriter workload).
- **Ranking:** ROC-AUC and **Precision-Recall AUC (PR-AUC)** (especially informative under class imbalance).
- **Probability Quality:** Calibration curve, Brier score, and Expected Calibration Error (ECE); apply calibration (`Platt`/sigmoid or isotonic) fitted strictly on validation data if warranted.

### Mandatory Subgroup Slices (No Hiding Weak Slices)
Every model comparison reports metrics separately for:
1. Overall test set.
2. `PRIVATE_CAR` vs `TWO_WHEELER`.
3. Each of the 4 amendment categories (`VEHICLE_INFO`, `COVERAGE_IDV`, `OWNERSHIP_USAGE`, `CLAIMS_RISK`).
4. Held-out unseen synthetic scenario templates.

### Threshold Tuning
- Evaluate precision/recall/FNR/workload trade-offs across thresholds to recommend initial `low_max` and `medium_max` cutoffs.
- In runtime operation, thresholds are stored in PostgreSQL (`risk_threshold_configs`) and configurable by `Auditor / Manager` with full audit logging.

### Critical Validity Disclaimer
> **Model evaluation performed on synthetic adverse outcomes does not establish real-world predictive validity.** It verifies pipeline correctness, leakage prevention, ranking behaviour on documented scenarios, and subgroup monitoring readiness. The model must **not** be claimed as production-validated until trained and evaluated on real historical Indian motor-insurance amendment and outcome data.

---

## 11. Prediction Workflow, Versioning & Policy-Level Risk

- **Preliminary Assessment:** Triggered during amendment drafting/data entry (`assessment_stage = PRELIMINARY`).
- **Final Assessment:** Triggered after submission and mandatory rule checks (`assessment_stage = FINAL`).
- **Versioning:** Resubmitting/correcting an amendment creates `version_number + 1`, runs fresh rule checks and a fresh ML assessment referencing the active `model_version`, and preserves all previous versions and assessments immutably.
- **Policy-Level Risk:** Calculated from active latest-version amendments via:
  - Noisy-OR heuristic: $1 - \prod_i (1 - p_i)$ (never additive!).
  - Max amendment risk: $\max_i(p_i)$.
  - Chronological risk trend chart series.

---

## 12. Explainability (SHAP)

*Status: **Completed (Milestone 2)** — Implemented in [backend/ml/explainability/shap_explainer.py](backend/ml/explainability/shap_explainer.py) (`TreeExplainer` for XGBoost/RF handling 3D `(n, p, 2)` RF output; `LinearExplainer` for Logistic Regression).*

- Use `shap.TreeExplainer` for XGBoost / Random Forest or `shap.LinearExplainer` for Logistic Regression depending on the selected active model.
- Return top risk-increasing features (positive contribution) and risk-decreasing features (negative contribution) mapped to human-readable insurance labels.
- UI and API responses must explicitly label these as **model-associated contributing factors**, **not** causal explanations.

---

## 13. Hybrid Recommendation Engine & Business Rules

*Status: **Implemented (Milestone 3)** in [rules_engine.py](backend/app/services/rules_engine.py) and [recommendation_engine.py](backend/app/services/recommendation_engine.py) — strictly separated from ML predictions.*

ML risk, explainability, deterministic rules, and workflow routing remain separate modules:

- **Example Mandatory Rules (produce `BLOCKED_ON_HOLD` on failure):**
  - Amendment effective date outside valid policy period.
  - Missing mandatory supporting declaration/documentation indicator for high-impact changes (e.g., RC transfer doc for ownership transfer).
  - Invalid NCB slab value or claiming positive NCB immediately following a disclosed OD claim without valid recovery rule.
  - IDV outside permitted structural bounds or negative/zero coverage values.
  - Incompatible coverage combinations (e.g., Zero Depreciation add-on on TP-only policy).
- **Example Actions Generated:**
  - `REQUEST_SUPPORTING_DOCUMENTS`
  - `REQUEST_ADDITIONAL_INFO`
  - `FLAG_COVERAGE_CONFLICT`
  - `SEND_TO_UNDERWRITER`
  - `ESCALATE_DETAILED_REVIEW`
- **Routing:**
  - Any mandatory rule failure → `BLOCKED_ON_HOLD` (correction or authorised review; never silently ignored).
  - Mandatory pass + `LOW` → `SIMPLIFIED_PROCESSING_QUEUE` (**no automatic approval**).
  - Mandatory pass + `MEDIUM` → `UNDERWRITER_REVIEW`.
  - Mandatory pass + `HIGH` → `PRIORITY_UNDERWRITER_REVIEW`.

---

## 14. Model Persistence & Controlled Retraining

*Status: **Implemented (Milestones 2–3)** in [model_registry.py](backend/ml/registry/model_registry.py) and [retraining_service.py](backend/app/services/retraining_service.py) — requires explicit `AUDITOR_MANAGER` approval; never auto-retrains.*

- Serialise full preprocessing + model (+ optional calibrator) pipeline with `joblib`.
- Store metadata, training window, feature schema hash, metrics (overall + subgroups), and artifact path in `backend/ml/registry/` and mirror in PostgreSQL `model_registry`.
- **Retraining workflow (manual/scheduled trigger, never automatic on new outcome):**
  1. Collect matured outcomes (`PENDING` excluded).
  2. Verify completeness & class distribution.
  3. Build policy-level + time-based split.
  4. Train candidate models.
  5. Evaluate candidate vs currently active model (overall + subgroups).
  6. Require explicit `Auditor / Manager` approval before promotion.
  7. Retain prior model artifacts for instant rollback.

---

## 15. PDF Document Management & Local Advisory OCR (Phase 2)

*Status: **Implemented (Milestone 3 + Phase 2 OCR)** in [document_service.py](backend/app/services/document_service.py), [ocr_service.py](backend/app/services/ocr_service.py), and [documents.py](backend/app/api/v1/documents.py).*

- Accepted format: PDF only (`.pdf` extension, `application/pdf` MIME, `%PDF-` header check).
- Size limit configurable (`MAX_PDF_SIZE_MB`, default `10` MB).
- Stored under UUID-generated filenames in `storage/documents/` (no client-supplied paths).
- Linked to `amendment_version_id`; downloaded/viewed strictly via authenticated, RBAC-checked API endpoint.
- **Local Advisory OCR (Phase 2 — `ADR-021`, supersedes MVP `ADR-009`):**
  - Digital-first hybrid pipeline: **PyMuPDF (`pymupdf`)** extracts native embedded text first; scanned/image-only pages fall back to 300-DPI rasterization + **Pillow** preprocessing + local **Tesseract OCR (`pytesseract`)** — 100% offline/on-premise.
  - Parses Indian motor fields (`registration_number`, `policy_number`, `chassis_number`, `engine_number`, `idv_inr`, `ncb_pct`, `fuel_type`, `owner_name`, `transfer_date`, `claim_date`, `cng_lpg_retrofit_mentioned`) with page/method/confidence metadata.
  - Cross-checks extracted values against `policy` and `amendment_version.payload_snapshot` as **strictly advisory** `WARNING`/`INFO` findings (`OCR_REG_NUMBER_MISMATCH`, `OCR_POLICY_NUMBER_MISMATCH`, `OCR_NCB_MISMATCH`, `OCR_IDV_DEVIATION`, `OCR_FUEL_MISMATCH`, `OCR_LOW_CONFIDENCE`). Never alters ML probabilities, mandatory rules, or workflow routing.
  - Append-only history stored in `document_ocr_extractions` (Alembic migration `0002_add_document_ocr`); human verification (`VERIFIED` / `FLAGGED_MISMATCH`) restricted to `UNDERWRITER` / `AUDITOR_MANAGER` and logged in `audit_logs`.
  - Endpoints: `GET /documents/{doc_id}/ocr`, `GET /documents/{doc_id}/ocr/history`, `POST /documents/{doc_id}/ocr/run`, `POST /documents/{doc_id}/ocr/verify`.

---

## 16. Authentication, Security & RBAC

*Status: **Implemented (Milestone 3)** in [security.py](backend/app/core/security.py), [deps.py](backend/app/core/deps.py), and [auth.py](backend/app/api/v1/auth.py) — bcrypt (12 rounds), JWT access/refresh, single-use SHA-256-hashed password reset tokens, server-side RBAC, no public self-registration.*

- Password hashing with `bcrypt` or `argon2` (never plain text).
- JWT access tokens (short-lived) and refresh tokens (configurable expiry).
- Password reset flow using single-use hashed expiring tokens.
- No public self-registration.
- Seeded demo accounts (credentials configured via `.env`, documented locally once implemented in Milestone 3, never hardcoded in production).
- Server-side RBAC dependencies on every protected route:

| Capability | Policy Administrator | Underwriter | Auditor / Manager |
| --- | :---: | :---: | :---: |
| Create / manage policies | Yes | Read | Read |
| Draft, submit, correct amendments | Yes | Read (assigned/queue) | Read |
| Upload supporting PDFs | Yes | Read/inspect | Read/inspect |
| View preliminary & final ML risk | Yes | Yes | Yes |
| Approve / reject / request info | No | Yes | Read |
| View audit logs & historical decisions | Own items | Assigned/review items | Full |
| Configure risk thresholds | No | No | Yes |
| Monitor ML metrics & approve retraining deploy | No | No | Yes |

---

## 17. Implemented REST API Design (`/api/v1` — 29 Paths)

*Status: **Implemented & Integration-Tested (Milestone 3)** — OpenAPI schema verified (`29` paths).*

- **Auth:** `POST /auth/login`, `POST /auth/refresh`, `POST /auth/logout`, `GET /auth/me`, `POST /auth/password-reset/request`, `POST /auth/password-reset/confirm`.
- **Policies:** `GET /policies`, `POST /policies`, `GET /policies/{policy_id}`, `PATCH /policies/{policy_id}`, `GET /policies/{policy_id}/risk-summary` (non-additive policy risk + trend).
- **Amendments & Versioning:** `GET /amendments`, `POST /amendments`, `POST /amendments/preliminary-assess`, `GET /amendments/{id}`, `POST /amendments/{id}/versions` (correction/resubmission), `GET /amendments/{id}/versions`, `GET /amendments/{id}/versions/{v}/compare/{v2}`.
- **Documents:** `POST /amendments/{id}/versions/{v}/documents`, `GET /documents/{doc_id}/download`.
- **Underwriting:** `GET /underwriter/queue`, `POST /amendments/{id}/reviews` (approve / reject / request info + comment).
- **Outcomes:** `POST /amendments/{id}/outcomes`, `PATCH /outcomes/{outcome_id}` (late-reported dispute handling).
- **Governance / Auditor:** `GET /audit-logs`, `GET /analytics/dashboard`, `GET /thresholds`, `POST /thresholds` (audited update), `GET /models`, `GET /models/{version}/metrics`, `POST /models/retrain` (trigger candidate run), `POST /models/{version}/approve-deploy`, `POST /models/{version}/rollback`.

---

## 18. Implementation Progress

| Milestone | Scope | Status | Notes |
| --- | --- | --- | --- |
| **Milestone 0** | Workspace inspection, architecture, directory layout & docs | **Completed** | Architecture & docs finalised |
| **Milestone 1** | Data Engineering (research, schema, synthetic data, EDA) | **Completed** | `4,800` policies, `10,103` rows, `27/27` checks & `5/5` tests passed |
| **Milestone 2** | Machine Learning (LR, RF, XGBoost, eval, SHAP, registry) | **Completed** | XGBoost `v1.0.0` ACTIVE; Test ROC-AUC `0.695`, PR-AUC `0.443`, `11/11` tests pass |
| **Milestone 3** | Backend (PostgreSQL, FastAPI, RBAC, rules, PDFs, retraining) | **Completed** | `29` endpoints, `13` tables (`10/10` native `jsonb`), verified on live PostgreSQL 17.5 |
| **Milestone 4** | Frontend (React + TS + Tailwind dashboards & workflows) | **Completed** | `12` pages, shared RBAC shell, Recharts, `tsc` & `vite build` clean |
| **Milestone 5** | Integration, end-to-end testing & demo scenarios | **Completed** | `20/20` pytest, `ruff` clean, live HTTP smoke test, `docs/DEMO_SCENARIOS.md` |

---

## 19. Known Limitations

1. **No public Indian amendment-to-outcome dataset:** Real-world predictive validity cannot be proven with synthetic outcome labels.
2. **PostgreSQL not yet installed locally:** Required before Milestone 3 execution.
3. **No OCR / AI document reading in MVP:** Supporting PDFs require manual underwriter inspection.
4. **Noisy-OR policy risk aggregation assumes conditional independence:** Displayed as a heuristic indicator alongside max amendment risk and trend.
5. **SHAP attributions describe statistical model associations, not causation.**

---

## 20. Future Improvements

- Integration with verified insurer historical amendment and claim-dispute data for real-world retraining and actuarial calibration.
- Multi-label / multi-head models predicting separate probabilities for claim dispute, rejection/reversal, and administrative inconsistency.
- Commercial vehicle support and fleet-level risk analytics.
- Optional assisted document verification pipeline (separate human-in-the-loop phase).
- Drift monitoring (PSI / feature drift / calibration drift) and scheduled retraining orchestration.
- Cloud object storage (S3/Azure Blob) and managed secrets for production deployment.
