# PROJECT CHECKLIST — Agnal

**Project:** Insurance Policy Change Impact and Risk Prediction – Agnal  
**Rule:** Never mark an item `Completed` before it is implemented and verified. Update this file at the end of every milestone.

**Status Legend:** `[x]` Completed | `[~]` In Progress | `[ ]` Pending | `[!]` Blocked

---

## Environment & Prerequisites

- `[x]` Python `3.12.8` installed
- `[x]` Node.js `v22.15.1` & npm `10.9.2` installed
- `[x]` Git `2.55.0.windows.5` installed
- `[x]` Project-local virtual environment `backend/.venv` created *(Completed — Milestone 1)*
- `[x]` Python ML & backend packages installed in `backend/.venv` (`pandas 2.3.3`, `numpy 2.6.0`, `scikit-learn 1.10.0`, `xgboost 3.5.0`, `shap 0.54.1`, `matplotlib 3.11.2`, `seaborn 0.13.2`, `fastapi 0.170.4`, `SQLAlchemy 2.1.10`, `alembic 1.20.1`, `psycopg 3.3.11`, `PyJWT 2.15.1`, `bcrypt 5.1.0`, `pytest 9.2.0`) *(Completed — Milestone 1)*
- `[x]` **PostgreSQL 17.5 installed & running locally** *(user-space portable EDB binaries at `%LOCALAPPDATA%\PostgreSQL\17`, no admin required; Alembic `upgrade head`, `14` tables, `10/10` native `jsonb` columns, demo seeding, and `9/9` API+E2E tests passed on live PostgreSQL)*

---

## Milestone 0 — Workspace and Architecture (`Completed`)

- `[x]` Inspect existing workspace (confirmed empty directory at workspace root)
- `[x]` Inspect installed tools, versions, and missing prerequisites
- `[x]` Finalise modular repository directory structure (32 leaf directories with `.gitkeep`)
- `[x]` Create `.gitignore` (excludes `.env`, venvs, `node_modules`, PDFs, large datasets, model binaries)
- `[x]` Create `.env.example` with safe placeholder values only
- `[x]` Create `datasets/README.md` documenting data layout, source hierarchy, and provenance rules
- `[x]` Create `docs/architecture/SYSTEM_ARCHITECTURE.md` with Mermaid component, workflow, versioning, and retraining diagrams
- `[x]` Create `PROJECT_DOCUMENTATION.md` (central source of truth)
- `[x]` Create `DECISIONS.md` (`ADR-001` through `ADR-011`) and `docs/decisions/README.md`
- `[x]` Create `BACKEND_GUIDE.md`
- `[x]` Create `FRONTEND_GUIDE.md`
- `[x]` Create `README.md`
- `[x]` Create `CHANGELOG.md`
- `[x]` Verify created structure and documentation files

---

## Milestone 1 — Data Engineering (`Completed`)

- `[x]` Research publicly available Indian motor insurance & vehicle datasets (Kaggle, Hugging Face, IRDAI, MoRTH/IMT)
- `[x]` Document verified sources, coverage, and limitations honestly in `docs/data/DATA_SOURCES_AND_ASSUMPTIONS.md`
- `[x]` Record official regulatory baseline schedules (GR-8 IDV depreciation, GR-27 NCB slabs, GR-17 transfer, MoRTH TP rates, Zone A/B, voluntary deductibles) in `backend/ml/data/reference/`
- `[x]` Finalise unified policy, amendment, and outcome dataset schema (`backend/ml/data/schema.py`, including `LEAKAGE_FORBIDDEN_COLUMNS`)
- `[x]` Implement reproducible synthetic data generator covering Private Cars & Two-Wheelers and all 4 amendment categories (`backend/ml/data/generate_synthetic_data.py`)
- `[x]` Include record-level provenance (`public`, `derived`, `synthetic`) and scenario template tracking
- `[x]` Implement outcome observation window (policy expiry + configurable 90-day lag) with `PENDING` censoring (`1,950` pending rows with null targets)
- `[x]` Design 4 policy-isolated held-out unseen synthetic scenario templates (`480` isolated policies, `0` overlap)
- `[x]` Implement data validation & consistency checks (`backend/ml/data/validate_data.py` — `27/27` PASS)
- `[x]` Generate exploratory data analysis (EDA) report and 4 figures (`docs/data/EDA_REPORT.md` & `docs/data/figures/`)
- `[x]` Run `pytest` suite (`backend/tests/test_data_engineering.py` — `5/5` passed), update docs, checklist, `CHANGELOG.md`, and `DECISIONS.md`

---

## Milestone 2 — Machine Learning (`Completed` — Highest Priority)

- `[x]` Implement leakage-free preprocessing pipeline (`backend/ml/preprocessing/pipeline.py`)
- `[x]` Implement feature engineering module strictly using prediction-time attributes (`backend/ml/features/engineer.py`)
- `[x]` Implement policy-level + time-based train/val/test split + unseen template holdout (`backend/ml/preprocessing/splitting.py`)
- `[x]` Exclude `Pending` records from training and negative labels (`1,950` rows excluded)
- `[x]` Add automated leakage-prevention unit tests (`backend/tests/test_ml_pipeline.py`)
- `[x]` Train and tune **Logistic Regression** (5-fold `GroupKFold`, Platt-calibrated)
- `[x]` Train and tune **Random Forest** (5-fold `GroupKFold`, raw Brier kept)
- `[x]` Train and tune **XGBoost** (5-fold `GroupKFold`, Platt-calibrated — selected `ACTIVE` `v1.0.0`)
- `[x]` Evaluate all models (Precision, Recall, F1, ROC-AUC, PR-AUC, Confusion Matrix, FNR, Calibration / Brier / ECE)
- `[x]` Evaluate subgroup slices: Private Cars vs Two-Wheelers, all 4 amendment categories, unseen scenario templates
- `[x]` Perform threshold tuning on validation set (`low_max=0.16`, `medium_max=0.39`)
- `[x]` Implement SHAP explainability (`backend/ml/explainability/shap_explainer.py`, association-not-causation disclaimer)
- `[x]` Persist selected pipeline & archived candidates with `joblib` and metadata JSON in `backend/ml/registry/`
- `[x]` Write ML evaluation & model selection report + 5 figures in `docs/ml/`
- `[x]` Run full `pytest` suite (`11/11` passed), update docs, checklist, `CHANGELOG.md`, and `DECISIONS.md`

---

## Milestone 3 — Backend (`Completed` — Verified on Live PostgreSQL 17.5)

- `[x]` **Verify local PostgreSQL 17.5 installation and create database** *(`agnal_insurance_risk` & `agnal_insurance_risk_test` created, `14` tables, `10/10` native `jsonb` verified via `scripts/verify_postgres.py`)*
- `[x]` Define SQLAlchemy 2.0 models (all 13 core tables, `JSONB` variant, append-only immutability rules) (`backend/app/models/entities.py`)
- `[x]` Set up Alembic migrations and initial schema migration (`backend/alembic/`, `0001_initial_schema.py` — verified `upgrade head`)
- `[x]` Implement config management (`pydantic-settings`) and secure JWT + bcrypt auth (`backend/app/core/`)
- `[x]` Implement password reset flow (SHA-256 hashed expiring single-use tokens) and confirm no public self-registration (`404`)
- `[x]` Seed demo accounts for all 3 roles + default thresholds + ML registry sync (`backend/app/core/seed_demo_users.py`)
- `[x]` Implement server-side RBAC dependencies on all protected endpoints (`backend/app/core/deps.py`)
- `[x]` Implement Policy CRUD + non-additive policy-level risk summary API (Noisy-OR + max + trend)
- `[x]` Implement Amendment CRUD, preliminary assessment, final assessment, immutable versioning & version diff APIs
- `[x]` Implement Prediction & SHAP Explainability service loading real active model `v1.0.0` from registry
- `[x]` Implement deterministic Business Rules Engine (6 mandatory + 4 warning rules) separate from ML
- `[x]` Implement Hybrid Recommendation Engine & Risk-Based Workflow Router (`BLOCKED_ON_HOLD`, `SIMPLIFIED_QUEUE` no auto-approve, `UNDERWRITER_REVIEW`, `PRIORITY_UNDERWRITER_REVIEW`)
- `[x]` Implement PDF upload/validation/download service (manual inspection only; `.pdf` + MIME + `%PDF-` magic bytes + 10 MB cap)
- `[x]` Implement Underwriter review endpoints (queue priority order, approve/reject/request-info, mandatory-rule override guard)
- `[x]` Implement Outcome recording endpoints (respecting 90-day lag + `PENDING` null rule + late-reported disputes)
- `[x]` Implement Audit Logging, configurable Risk Thresholds (Auditor/Manager only, audited), and Analytics endpoints
- `[x]` Implement Model Registry & Controlled Retraining workflow APIs (readiness check, approve-deploy, rollback — no auto-retrain)
- `[x]` Write backend unit & API integration tests (`backend/tests/test_backend_api.py` — `15/15` total tests passing)
- `[x]` Update docs, checklist, `CHANGELOG.md`, and `DECISIONS.md`

---

## Milestone 4 — Frontend (`Completed`)

- `[x]` Scaffold React 18 + TypeScript + Vite 6 + Tailwind CSS 3 project inside `frontend/` (`176` npm packages installed)
- `[x]` Configure typed API client (`frontend/src/services/apiClient.ts`), JWT session storage, automatic `/auth/refresh`, and `<ProtectedRoute>`
- `[x]` Build authentication screens (`LoginPage` with demo quick-fill & no self-registration; `PasswordResetPage` two-step flow)
- `[x]` Build single shared dashboard layout (`DashboardLayout`) with role-specific navigation, KPIs, and actions
- `[x]` Build Policy Management pages (`PoliciesPage`, `PolicyDetailPage`) with non-additive Noisy-OR risk summary & Recharts trend chart
- `[x]` Build Amendment Submission page (`AmendmentSubmitPage`) with all 4 categories & live Preliminary ML Risk Assessment preview
- `[x]` Build Final Risk Assessment panel (`RiskAssessmentPanel`) strictly separating ML tier, SHAP increasing/decreasing drivers + disclaimer, recommendations, and deterministic rules
- `[x]` Build manual PDF upload & authenticated blob download component (no OCR/AI extraction notice)
- `[x]` Build Amendment Version History, side-by-side comparison diff, and correction/resubmission form (`AmendmentDetailPage`)
- `[x]` Build Underwriter prioritized Review Queue (`UnderwriterQueuePage`) and decision panel (blocking approval on mandatory rule failure)
- `[x]` Build Auditor/Manager views (`ThresholdsGovernancePage`, `ModelGovernancePage` with subgroup/holdout metrics + synthetic disclaimer + retraining readiness + deploy/rollback, `AuditLogsPage`)
- `[x]` Run frontend typecheck & production build (`npx tsc --noEmit` & `npm run build` — exit `0`, `frontend/dist/` built cleanly)
- `[x]` Update docs, checklist, `CHANGELOG.md`, and `DECISIONS.md`

---

## Milestone 5 — Integration and Testing (`Completed` — MVP Ready)

- `[x]` Fix Starlette `HTTP_413_CONTENT_TOO_LARGE` deprecation warning and verify zero `ruff` E/F errors
- `[x]` Create idempotent end-to-end demo scenario seeder (`scripts/seed_demo_scenarios.py` — 4 Indian motor scenarios)
- `[x]` Write E2E, CORS, JWT tampering, PDF path-traversal & model rollback test suite (`backend/tests/test_e2e_scenarios.py`)
- `[x]` Execute full automated test suite (`pytest backend/tests/ -v` — `20/20` passed)
- `[x]` Execute live full-stack HTTP smoke test (`uvicorn` + `vite preview` + live 3-role logins + CORS + live XGBoost/SHAP over HTTP)
- `[x]` Verify all 3 roles and RBAC denial checks on unauthorised endpoints
- `[x]` Verify full amendment workflows (`SIMPLIFIED_QUEUE` no auto-approve, `UNDERWRITER_REVIEW`, `PRIORITY_UNDERWRITER_REVIEW`, `BLOCKED_ON_HOLD`)
- `[x]` Verify immutable versioning (`v1`→`v2`), non-additive Noisy-OR policy risk, outcome lag window & late-reported dispute
- `[x]` Verify audited threshold updates and controlled model rollback/reactivation flow
- `[x]` Audit repository hygiene (no `.env`, no stray PDFs in `storage/documents/`, `registry_index.json` active `v1.0.0` intact)
- `[x]` Write [docs/DEMO_SCENARIOS.md](docs/DEMO_SCENARIOS.md) and finalise `README.md`, `PROJECT_DOCUMENTATION.md`, `PROJECT_CHECKLIST.md`, `DECISIONS.md`, and `CHANGELOG.md`
- `[x]` **Live local PostgreSQL 17.5 verification** *(`scripts.verify_postgres` passed: Alembic `upgrade head`, `14` tables, `10/10` native `jsonb`, demo seed `4` policies / `5` amendments / `6` versions, and `9/9` API+E2E tests green on live PostgreSQL)*
