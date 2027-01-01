# Architecture & Technical Decisions (ADR Log)

**Project:** Insurance Policy Change Impact and Risk Prediction  
**Purpose:** Record significant architectural, ML, data, and security decisions with rationale and consequences. Read this file before starting each new milestone.

---

## ADR-001: Use Workspace Root as Repository Root
- **Status:** Accepted (Milestone 0)
- **Context:** The user's VS Code workspace (`Insurance Policy Change Impact and Risk Prediction`) is empty and ready to house the project directly.
- **Decision:** Place the repository layout (`backend/`, `frontend/`, `datasets/`, `storage/`, `scripts/`, `docs/`, and root Markdown docs) directly at the workspace root rather than creating an extra nested folder.
- **Consequences:** Cleaner paths, simpler IDE navigation, and direct compatibility with `.env`, `.gitignore`, and relative scripts.

---

## ADR-002: Modular Monolith Backend + Decoupled Offline ML Pipeline
- **Status:** Accepted (Milestone 0)
- **Context:** MVP requires a full-stack application with reproducible ML training, explainability, RBAC, versioning, and audit logging without unnecessary infrastructure overhead.
- **Decision:** Build the backend as a layered FastAPI modular monolith (`api` → `services` → `repositories` → `models`) and keep data engineering, training, evaluation, calibration, and registry management in a decoupled `backend/ml/` package. The API loads only the approved active model artifact read-only.
- **Consequences:** Zero microservice/orchestrator sprawl while preserving clean boundaries for future extraction if scale demands it.

---

## ADR-003: Unified Binary Classification Target with Granular Outcome Fields
- **Status:** Accepted (Milestone 0)
- **Context:** Policies experience four amendment categories, each capable of leading to distinct adverse outcomes (claim dispute, amendment rejection/reversal, material administrative inconsistency).
- **Decision:** Train one unified binary classifier predicting `adverse_outcome` (`0` = no adverse outcome, `1` = at least one adverse outcome), while persisting separate outcome columns:
  - `claim_dispute_flag`
  - `amendment_rejection_reversal_flag`
  - `material_admin_inconsistency_flag`
  An underwriter rejecting a proposed amendment during review is **not** automatically labelled `adverse_outcome = 1` unless it meets the defined target criteria (e.g., reversal/dispute/material inconsistency).
- **Consequences:** Supports stronger sample efficiency and a single consistent risk score across categories while preserving granular auditability and future multi-label expansion.

---

## ADR-004: Outcome Observation Window & Censoring Policy
- **Status:** Accepted (Milestone 0)
- **Context:** Disputes and administrative inconsistencies often surface weeks after an amendment or policy expiry. Treating recent, unobserved amendments as `0` creates severe right-censoring bias and false negatives.
- **Decision:** Define the observation window as `amendment_effective_date` through `policy_expiry_date + reporting_lag_days` (default `90` days, configurable). Track `outcome_status` in `{Pending, Adverse, No adverse outcome}`. Records whose observation window is incomplete remain `Pending` (`adverse_outcome = NULL`) and are **strictly excluded** from training and binary evaluation as negative labels. Late-reported disputes update outcome history with audit timestamps without overwriting prior assessments.
- **Consequences:** Prevents label corruption from right-censoring and prepares the platform for realistic production outcome maturity.

---

## ADR-005: Policy-Level + Time-Based Splitting & Unseen Scenario Holdout
- **Status:** Accepted (Milestone 0)
- **Context:** A single policy can have multiple amendments and versions. Random row splits leak policy traits across train/test and overestimate generalisation. Synthetic data generated from templates also risks models memorising template artifacts.
- **Decision:**
  1. Group all amendments and versions by `policy_id` so no policy spans train, validation, and test sets.
  2. Apply temporal ordering so validation and test splits evaluate later amendment periods than training.
  3. Hold out a dedicated set of **unseen synthetic scenario templates** for an additional out-of-distribution stress test reported separately.
- **Consequences:** More honest evaluation metrics, lower leakage risk, and clear visibility into template generalisation.

---

## ADR-006: Strict Separation of ML, Explainability, Business Rules & Workflow
- **Status:** Accepted (Milestone 0)
- **Context:** Insurance compliance requires deterministic enforcement of mandatory IRDAI/policy rules, transparent human oversight, and no black-box automated approvals.
- **Decision:** Keep four layers strictly independent:
  1. **ML Model:** Probability estimate (`0–100%`) of `adverse_outcome`.
  2. **Explainability (SHAP):** Associative risk-increasing / risk-decreasing factor attributions (never framed as causal).
  3. **Business Rules Engine:** Deterministic mandatory checks and coverage conflict flags.
  4. **Workflow Router:** Routes `BLOCKED_ON_HOLD` when any mandatory rule fails; otherwise routes `LOW` (simplified queue, **no auto-approval**), `MEDIUM` (underwriter review), or `HIGH` (priority underwriter review).
- **Consequences:** Mandatory violations can never be masked by a low ML score, and the ML model never makes final approval decisions.

---

## ADR-007: Non-Additive Policy-Level Risk Aggregation
- **Status:** Accepted (Milestone 0)
- **Context:** Summing amendment probabilities across a policy can exceed 100% and misrepresents cumulative risk.
- **Decision:** Compute policy-level risk summaries using:
  - Noisy-OR probability: $1 - \prod_i (1 - p_i)$ across active latest-version amendments (bounded in $[0, 1]$, explicitly documented as an independence heuristic).
  - Maximum amendment risk: $\max_i(p_i)$.
  - Latest amendment risk and chronological trend series.
- **Consequences:** Mathematically bounded, interpretable policy-level indicators suitable for underwriter and auditor dashboards.

---

## ADR-008: Append-Only Amendment Versioning & Immutable Assessments
- **Status:** Accepted (Milestone 0)
- **Context:** Corrections, resubmissions, threshold changes, and late disputes require full regulatory auditability.
- **Decision:** Every correction creates a new `amendment_versions` row (`version_number + 1`). Prior versions, `risk_assessments`, `rule_evaluations`, `model_version` references, and `audit_logs` are never overwritten or deleted.
- **Consequences:** Complete historical traceability and reproducible side-by-side comparison of risk before and after corrections.

---

## ADR-009: Manual PDF Document Management Only (MVP Scope)
- **Status:** Accepted (Milestone 0)
- **Context:** Adding OCR or LLM document extraction would distract from the core ML objective and introduce unnecessary dependencies and error sources.
- **Decision:** Support PDF upload, file validation (extension, MIME, PDF magic bytes, size limit), metadata persistence tied to `amendment_version_id`, and authenticated manual viewing/downloading only. Explicitly exclude OCR, AI extraction, automated document analysis, and form auto-population from MVP.
- **Consequences:** Tight scope, predictable security surface, and clear MVP boundaries.

---

## ADR-010: Isolated Python 3.12 Virtualenv (`backend/.venv`) & Local PostgreSQL Prerequisite
- **Status:** Accepted (Milestone 0)
- **Context:** Environment inspection confirmed Python `3.12.8`, Node.js `v22.15.1`, and Git `2.55.0`, with several global Python packages already installed. However, PostgreSQL and Docker are not installed, and ML/DB packages (`xgboost`, `shap`, `alembic`, `psycopg`, `pytest`, `matplotlib`, `seaborn`) are not yet installed.
- **Decision:** Use a dedicated project-local virtual environment at `backend/.venv` (keeping global Python clean) and require a local PostgreSQL installation before Milestone 3 (Backend). Milestones 1–2 (Data Engineering & ML) can proceed cleanly inside `backend/.venv` without PostgreSQL.
- **Consequences:** Reproducible dependency isolation and early visibility into the PostgreSQL prerequisite.

---

## ADR-011: Single Shared Dashboard Shell with RBAC (React + TS + Tailwind + Vite)
- **Status:** Accepted (Milestone 0)
- **Context:** The application serves three roles (`Policy Administrator`, `Underwriter`, `Auditor / Manager`) with no general Administrator role in MVP and no public self-registration.
- **Decision:** Use one cohesive React + TypeScript + Tailwind CSS (Vite) dashboard layout whose navigation, KPI cards, queues, and actions adapt to the authenticated user's role. Backend FastAPI dependencies remain the authoritative security boundary.
- **Consequences:** Consistent enterprise insurance UX, reduced duplicated UI code, and clean RBAC enforcement.

---

## ADR-012: Version-Controlled Regulatory Reference Tables
- **Status:** Accepted (Milestone 1)
- **Context:** Official Indian Motor Tariff schedules (GR-8 IDV depreciation, GR-27 NCB slabs, MoRTH TP rates, Zone A/B list) and the 44-vehicle reference catalog must remain reproducible even though `datasets/external/` is gitignored.
- **Decision:** Store the canonical reference JSON/CSV files in `backend/ml/data/reference/` (tracked in Git) and copy them into `datasets/external/` during dataset generation for audit transparency.
- **Consequences:** Fresh clones can deterministically regenerate identical datasets without external network downloads or missing lookup tables.

---

## ADR-013: Latent Probabilistic Outcome Model & Policy-Isolated Unseen Holdout Templates
- **Status:** Accepted (Milestone 1)
- **Context:** Synthetic outcomes generated by deterministic rules inflate ML metrics and conceal leakage or overfitting.
- **Decision:** Generate adverse outcomes via a multi-factor non-linear log-odds model with Gaussian unobserved heterogeneity (`σ = 1.05`), generate `underwriter_review_outcome` independently, derive `adverse_outcome` strictly as the OR of the three granular flags for matured rows (`PENDING` stays `NULL`), and isolate 10% of policies (`480` policies) exclusively for 4 unseen scenario templates (`SCN_HOLDOUT_01..04`) plus routine baselines.
- **Consequences:** Produces realistic overlap (max univariate `|r| = 0.2348`, 28.57% matured adverse rate) and enables honest out-of-template stress testing in Milestone 2.

---

## ADR-014: Decoupled Platt Calibration Wrapper (`CalibratedRiskModel`) for Native SHAP
- **Status:** Accepted (Milestone 2)
- **Context:** Wrapping classifiers in `sklearn.calibration.CalibratedClassifierCV` hides the underlying tree/linear estimator from `shap.TreeExplainer` and `shap.LinearExplainer`, forcing slower model-agnostic approximations.
- **Decision:** Implement `CalibratedRiskModel` keeping the fitted `preprocessor`, base `estimator`, and optional validation-fitted 1D Platt logit `calibrator` cleanly separated. Keep the calibrator only when it improves or matches validation Brier score.
- **Consequences:** Fast, exact native SHAP explanations alongside well-calibrated probabilities (`ECE = 0.022` on test for `v1.0.0`).

---

## ADR-015: Objective Validation Selection & FNR-Prioritised Initial Thresholds
- **Status:** Accepted (Milestone 2)
- **Context:** Model choice and threshold tuning must never peek at `test` or `holdout_templates`, and missing genuinely adverse amendments carries higher business cost than extra simplified-queue checks.
- **Decision:** Select the active model strictly via validation composite score `0.55 * val_pr_auc + 0.35 * val_roc_auc + 0.10 * (1 - val_brier)` (**XGBoost** `0.55766`). Set initial validation-tuned default thresholds to `low_max = 0.16` (targeting `recall >= 0.85` / `FNR <= 0.15`) and `medium_max = 0.39` (concentrating ~20% highest-risk amendments into `HIGH` priority review). These remain runtime-configurable by `Auditor / Manager` in Milestone 3.
- **Consequences:** Transparent selection without test leakage, achieving `91.3%` test recall (`8.7%` FNR) and `4.6×` observed adverse-rate separation (`LOW` `10.69%` → `HIGH` `48.76%`).

---

## ADR-016: PostgreSQL-First ORM with `JSONB` Variant & Isolated Test Harness
- **Status:** Accepted (Milestone 3)
- **Context:** Production target is PostgreSQL, but PostgreSQL is not yet installed on the local development machine.
- **Decision:** Define all JSON columns using `JSON().with_variant(JSONB(), "postgresql")`, keep `DATABASE_URL` defaulting to `postgresql+psycopg://...`, and allow `pytest` / Alembic verification to run against an isolated temporary SQLite database (or live PostgreSQL via `TEST_DATABASE_URL`).
- **Consequences:** Zero code changes required when switching to live PostgreSQL; full API/migration testability achieved immediately while transparently flagging live PostgreSQL testing as pending install.

---

## ADR-017: Direct `bcrypt` Hashing, Single-Use Hashed Reset Tokens & `@motorrisk.in` Demo Domain
- **Status:** Accepted (Milestone 3)
- **Context:** `email-validator` (used by Pydantic `EmailStr`) rejects reserved `.local` TLDs, and password reset tokens must never be stored in plain text.
- **Decision:** Use direct `bcrypt` (12 rounds) for password hashing, SHA-256-hashed expiring single-use tokens in `password_reset_tokens` (exposing `dev_reset_token` strictly when `APP_ENV=development`), and `@motorrisk.in` for seeded local demo accounts (`policy.admin@motorrisk.in`, `underwriter@motorrisk.in`, `auditor.manager@motorrisk.in`).
- **Consequences:** Standards-compliant email validation, zero plain-text credentials or tokens persisted, and clean local password-reset verification.

---

## ADR-018: React 18 + Vite 6 + Tailwind 3 + Typed Fetch Client with Blob PDF Download
- **Status:** Accepted (Milestone 4)
- **Context:** Frontend needs a clean, enterprise insurance UI, role-adaptive navigation, charts, strict TypeScript alignment with FastAPI schemas, and secure PDF download without exposing JWTs in URLs.
- **Decision:** Build using React 18, TypeScript (strict), Vite 6, Tailwind CSS 3, React Router 6, Recharts, and Lucide Icons with a lightweight typed `fetch` wrapper supporting one-shot `/auth/refresh` retries and authenticated `Blob` downloads for PDFs. Keep ML risk badges, mandatory rule failures, and workflow status badges visually distinct across all screens.
- **Consequences:** Zero extra state-library bloat, fast production build (`7.47s`), strong compile-time type safety, and secure authenticated document access.

---

## ADR-019: Idempotent Demo Scenario Seeder & Live Full-Stack HTTP Smoke Verification
- **Status:** Accepted (Milestone 5)
- **Context:** End-to-end MVP verification must prove real ML inference, rules, versioning, auth, CORS, and production frontend serving without leaving stray files or mutating the active model registry.
- **Decision:** Provide `scripts/seed_demo_scenarios.py` invoking the real FastAPI domain services and active XGBoost `v1.0.0` model for 4 realistic Indian motor scenarios (`POL-DEMO-CAR-01`, `POL-DEMO-CAR-02`, `POL-DEMO-TW-01`, `POL-DEMO-TW-02`), and verify live `uvicorn` + `vite preview` communication over TCP HTTP inside an isolated temporary database.
- **Consequences:** Repeatable, honest demonstrations showing genuine ML risk tiers (`LOW` `14.81%` → `HIGH` `46.05%`), mandatory blocking (`BLOCKED_ON_HOLD`), immutable v1→v2 history, and clean repository hygiene.

---

## ADR-020: Non-Admin User-Space PostgreSQL 17.5 Setup & Live Verifier
- **Status:** Accepted (Post-MVP Patch `1.0.1`)
- **Context:** The local Windows account lacks Administrator/UAC privileges required by system-wide installers (`winget` / EDB installer).
- **Decision:** Install official EnterpriseDB PostgreSQL 17.5 x64 portable binaries into `%LOCALAPPDATA%\PostgreSQL\17` (core `pgsql/bin`, `pgsql/lib`, `pgsql/share` extracted via `tar.exe`), initialize a UTF-8 SCRAM-SHA-256 cluster with generated random credentials stored strictly in gitignored `.env`, provide `scripts/start_postgres.ps1` and `scripts/stop_postgres.ps1`, and run `scripts/verify_postgres.py`.
- **Consequences:** Full live PostgreSQL 17.5 verification achieved with zero admin rights (`14` tables, `10/10` native `jsonb` columns, demo seed, and `9/9` live API+E2E tests passing).

---

## ADR-021: Local Advisory PDF OCR via PyMuPDF + Tesseract (Supersedes ADR-009 for Phase 2)
- **Status:** Accepted (Phase 2)
- **Context:** Stakeholders requested automated extraction of Indian motor-insurance document fields (registration number, policy number, IDV, NCB %, fuel type, chassis/engine, dates) from uploaded PDFs while maintaining local PII data residency and zero external cloud dependencies.
- **Decision:** Implement a digital-first hybrid OCR pipeline in `backend/app/services/ocr_service.py` using **PyMuPDF (`pymupdf`)** for native text extraction and 300-DPI rendering + **Pillow** preprocessing + local **Tesseract OCR (`pytesseract`)** fallback for scanned pages. Persist every run in a new append-only `document_ocr_extractions` table (migration `0002_add_document_ocr`). Cross-check extracted fields strictly as **advisory** `WARNING` / `INFO` findings requiring human verification (`UNDERWRITER` / `AUDITOR_MANAGER`). Keep OCR completely decoupled from ML risk scoring and mandatory business rules (`ADR-006`).
- **Consequences:** Zero external PII transfer, fast native-PDF extraction with scanned-image fallback, immutable OCR run history and audit logging, and strict preservation of ML/workflow integrity.
