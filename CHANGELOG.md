# CHANGELOG

All notable project changes are recorded here by milestone.

---

## [0.1.0 - Milestone 0] — 2026-12-30
### Added
- Completed workspace inspection (`Python 3.12.8`, `Node.js v22.15.1`, `npm 10.9.2`, `Git 2.55.0`) and documented missing prerequisites (**PostgreSQL** before Milestone 3; ML/DB packages in `backend/.venv`).
- Created complete modular repository directory structure (32 leaf directories across `backend/`, `frontend/`, `datasets/`, `storage/`, `scripts/`, `docs/` with `.gitkeep` placeholders).
- Added `.gitignore` and `.env.example` (safe placeholders only; no secrets).
- Added `datasets/README.md` documenting directory layout, 3-tier source hierarchy, provenance tags, and synthetic-outcome caveat.
- Added `docs/architecture/SYSTEM_ARCHITECTURE.md` with Mermaid component, workflow, versioning, and controlled retraining diagrams.
- Added `PROJECT_DOCUMENTATION.md`, `PROJECT_CHECKLIST.md`, `DECISIONS.md` (`ADR-001`–`ADR-011`), `docs/decisions/README.md`, `BACKEND_GUIDE.md`, `FRONTEND_GUIDE.md`, `README.md`, and `CHANGELOG.md`.

### Notes
- No data generation, ML training, backend API, or frontend code was created in Milestone 0. All Milestones 1–5 remain `Pending`.

---

## [0.2.0 - Milestone 1] — 2026-12-30
### Added
- Created `backend/requirements.txt` and isolated Python `3.12.8` virtual environment (`backend/.venv`) with all Milestone 1–3 data, ML, backend, DB, auth, and test packages installed.
- Added version-controlled Tier 1 regulatory reference schedules and 44-vehicle Indian market catalog under `backend/ml/data/reference/` (GR-8 IDV depreciation, GR-27 NCB slabs, MoRTH 1-yr TP rates + voluntary deductibles, Zone A/B cities).
- Added unified dataset schema and `LEAKAGE_FORBIDDEN_COLUMNS` contract in `backend/ml/data/schema.py`.
- Added deterministic synthetic dataset generator (`backend/ml/data/generate_synthetic_data.py`), producing `4,800` policies (`480` isolated holdout), `10,103` amendment version rows (`9,109` unique amendments, `994` v2 resubmissions), `8,153` matured outcomes (`28.57%` adverse), `1,950` `PENDING` censored rows, and `319` late-reported adverse outcomes.
- Added automated validation suite (`backend/ml/data/validate_data.py` — `27/27` checks passing), EDA report & 4 figures (`backend/ml/data/eda_report.py`, `docs/data/EDA_REPORT.md`), data sources & assumptions log (`docs/data/DATA_SOURCES_AND_ASSUMPTIONS.md`), and `pytest` tests (`backend/tests/test_data_engineering.py` — `5/5` passing).
- Added `ADR-012` and `ADR-013` to `DECISIONS.md`.

### Fixed
- Dropped duplicate `policy_expiry_date` column from `outcomes_df` during merge in `build_unified_dataset` so `unified_amendments_dataset` retains clean canonical column names.

---

## [0.3.0 - Milestone 2] — 2026-12-30
### Added
- Implemented policy-level chronological splitting + unseen template holdout (`backend/ml/preprocessing/splitting.py`), excluding `1,950` `PENDING` rows with zero policy overlap.
- Implemented `AmendmentFeatureEngineer` (`backend/ml/features/engineer.py`) with 14 domain features and strict `LEAKAGE_FORBIDDEN_COLUMNS` enforcement.
- Implemented `CalibratedRiskModel` preprocessing/calibration wrapper (`backend/ml/preprocessing/pipeline.py`).
- Implemented evaluation metrics, subgroup slices, validation threshold tuning (`backend/ml/evaluation/metrics.py`), and 5 report figures (`backend/ml/evaluation/plots.py`).
- Implemented native SHAP explainer (`backend/ml/explainability/shap_explainer.py`) supporting Logistic Regression (`LinearExplainer`), Random Forest (3D slice extraction), and XGBoost (`TreeExplainer`) with explicit association-not-causation disclaimer.
- Implemented versioned Joblib model registry & runtime `predict_risk()` interface (`backend/ml/registry/model_registry.py`).
- Implemented reproducible 5-fold `GroupKFold` training/comparison pipeline (`backend/ml/training/train_models.py`), registering **XGBoost** as `ACTIVE` `v1.0.0` alongside archived Logistic Regression and Random Forest candidates.
- Generated `docs/ml/MODEL_EVALUATION_REPORT.md` + 5 charts and added `backend/tests/test_ml_pipeline.py` (`11/11` total tests passing).
- Added `ADR-014` and `ADR-015` to `DECISIONS.md`.

---

## [0.4.0 - Milestone 3] — 2026-12-30
### Added
- Implemented core FastAPI config (`pydantic-settings`), SQLAlchemy 2.0 PostgreSQL-first database setup, `bcrypt` + JWT auth, password reset, and server-side RBAC (`backend/app/core/`).
- Defined all 13 ORM tables (`backend/app/models/entities.py`), Alembic migrations (`backend/alembic/versions/0001_initial_schema.py`), and idempotent demo/registry seeder (`backend/app/core/seed_demo_users.py`).
- Implemented Pydantic v2 schemas (`backend/app/schemas/`), deterministic Indian motor-insurance rules engine (`rules_engine.py`), real ML + SHAP prediction service (`prediction_service.py`), hybrid recommendation & workflow router (`recommendation_engine.py`), non-additive Noisy-OR policy risk service (`policy_risk_service.py`), manual PDF validation/download service (`document_service.py`), amendment versioning service (`amendment_service.py`), audit service (`audit_service.py`), and controlled retraining/deploy/rollback service (`retraining_service.py`).
- Implemented all 29 REST API paths under `/api/v1` (`backend/app/api/v1/` and `backend/app/main.py`).
- Added comprehensive integration test suite (`backend/tests/test_backend_api.py` — `15/15` total tests passing) and verified Alembic `upgrade head` creates all 13 tables + `alembic_version`.
- Added `ADR-016` and `ADR-017` to `DECISIONS.md`.

### Fixed
- Updated default demo email domain from `@motorrisk.local` (rejected by `email-validator`) to `@motorrisk.in` in `config.py` and `.env.example`.

---

## [0.5.0 - Milestone 4] — 2026-12-30
### Added
- Scaffolded React 18 + TypeScript + Vite 6 + Tailwind CSS 3 frontend inside `frontend/` (`recharts`, `lucide-react`, `react-router-dom`).
- Implemented typed API client (`frontend/src/services/apiClient.ts`) with JWT auto-refresh on `401` and authenticated PDF blob downloads; added `AuthContext` and `<ProtectedRoute>`.
- Implemented shared `DashboardLayout`, `RiskAssessmentPanel` (SHAP +/- bars with association disclaimer, recommendations, deterministic rules table), and separated `RiskTierBadge`, `MandatoryRuleBadge`, and `WorkflowStatusBadge`.
- Implemented all 12 pages: `LoginPage`, `PasswordResetPage`, `DashboardPage`, `PoliciesPage`, `PolicyDetailPage` (Noisy-OR + trend chart), `AmendmentSubmitPage` (live preliminary ML assessment), `AmendmentsListPage`, `AmendmentDetailPage` (version history, side-by-side diffs, resubmission, manual PDF upload/download, underwriter review panel, 90-day outcome window), `UnderwriterQueuePage`, `ThresholdsGovernancePage`, `ModelGovernancePage` (subgroup/holdout tables, synthetic disclaimer, retraining check, deploy/rollback), and `AuditLogsPage`.
- Verified `npx tsc --noEmit` and `npm run build` pass cleanly (`frontend/dist/` built in 7.47s).
- Added `ADR-018` to `DECISIONS.md`.

---

## [1.0.0 - Milestone 5 MVP] — 2026-12-30
### Added
- Created idempotent demo scenario seeder (`scripts/seed_demo_scenarios.py`) populating 4 realistic Indian motor policies & workflows scored by real XGBoost `v1.0.0` + SHAP.
- Added Milestone 5 E2E & security test suite (`backend/tests/test_e2e_scenarios.py` — CORS, JWT tampering, RBAC boundaries, PDF path-traversal sanitization, model rollback drill).
- Executed live full-stack HTTP smoke test (`uvicorn` + `vite preview` + 3-role logins + live XGBoost/SHAP prediction over HTTP).
- Added `docs/DEMO_SCENARIOS.md` and `ADR-019`; finalised `README.md`, `PROJECT_DOCUMENTATION.md`, and `PROJECT_CHECKLIST.md`.

### Fixed
- Replaced deprecated `HTTP_413_REQUEST_ENTITY_TOO_LARGE` with `HTTP_413_CONTENT_TOO_LARGE` in `document_service.py`.
- Resolved 5 minor `ruff` E/F unused-import and style items across backend and tests (`ruff check --select E,F --ignore E501` clean).

---

## [1.0.1 - Live PostgreSQL 17.5 Verification] — 2026-12-30
### Added
- Installed official EnterpriseDB **PostgreSQL 17.5** portable binaries in user-space (`%LOCALAPPDATA%\PostgreSQL\17`, zero admin required) and initialized SCRAM-SHA-256 cluster + gitignored `.env`.
- Added `scripts/start_postgres.ps1`, `scripts/stop_postgres.ps1`, and `scripts/verify_postgres.py` (with `TEST_DATABASE_URL` isolation in `test_backend_api.py` and `test_e2e_scenarios.py`).
- Verified live PostgreSQL `17.5`: created `motor_insurance_risk` & `motor_insurance_risk_test`, ran Alembic `upgrade head`, verified `14` tables & `10/10` native `jsonb` columns, seeded demo scenarios, and passed `9/9` live API + E2E tests.
- Added `ADR-020` to `DECISIONS.md` and cleared the final `[!]` PostgreSQL checklist item.

---

## [1.1.0 - Phase 2 Local Advisory PDF OCR] — 2027-01-01
### Added
- Added `PyMuPDF`, `pytesseract`, and `Pillow` to `backend/requirements.txt` and installed into `backend/.venv` (using local Tesseract `v5.5.0`).
- Added env-driven OCR configuration settings (`OCR_ENABLED`, `TESSERACT_CMD`, `OCR_LANGUAGE`, `OCR_DPI`, `OCR_MAX_PAGES`, `OCR_TIMEOUT_SECONDS`, `OCR_MIN_NATIVE_TEXT_CHARS`) to `backend/app/core/config.py` and `.env.example`.
- Added append-only `DocumentOcrExtraction` ORM model (`document_ocr_extractions`) and Alembic migration `0002_add_document_ocr_extractions.py`.
- Implemented hybrid digital-first + Tesseract fallback OCR service (`backend/app/services/ocr_service.py`) with Indian motor-insurance field extractors, strictly advisory discrepancy checks (never altering ML probabilities or rules), background execution, and human verification.
- Added OCR endpoints in `backend/app/api/v1/documents.py` (`GET /documents/{id}/ocr`, `GET /documents/{id}/ocr/history`, `POST /documents/{id}/ocr/run`, `POST /documents/{id}/ocr/verify`) and enriched `DocumentRead` with `latest_ocr`.
- Added frontend OCR status badges, document type selector, polling while processing, expandable **OCR Inspection Panel**, advisory discrepancies list, raw text toggle, re-run trigger, and Underwriter/Auditor human verification controls in `AmendmentDetailPage.tsx` and `AmendmentSubmitPage.tsx`.
- Added `backend/tests/test_ocr.py` covering native PDF extraction, real Tesseract scanned-PDF OCR, advisory mismatch isolation, malformed PDF error handling, append-only re-run history, verification, and RBAC.
- Added `ADR-021` to `DECISIONS.md`.
