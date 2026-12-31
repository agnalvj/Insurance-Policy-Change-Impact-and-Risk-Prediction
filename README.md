# Insurance Policy Change Impact and Risk Prediction – Agnal

A full-stack Machine Learning application for **Indian motor insurance** (Private Cars & Two-Wheelers) that predicts the probability of an **adverse outcome** resulting from mid-term policy amendments (endorsements), combines ML probabilities with SHAP explainability and deterministic business rules, and supports audited underwriter workflows.

> **Current Status:** **MVP Complete (Milestones 0–5 Completed & Verified on Live PostgreSQL 17.5).**  
> All code, ML pipelines (`XGBoost v1.0.0` + SHAP), FastAPI backend (`29` endpoints, `13` PostgreSQL tables with native `jsonb`), React + TypeScript + Tailwind frontend (`12` pages), `20/20` automated tests (`9/9` re-verified directly against live PostgreSQL 17.5), and live full-stack HTTP smoke verification are complete. See [PROJECT_CHECKLIST.md](PROJECT_CHECKLIST.md) and [docs/DEMO_SCENARIOS.md](docs/DEMO_SCENARIOS.md).

---

## Core Objectives

- Predict adverse-outcome risk (`0–100%`) across **four amendment categories**:
  1. Vehicle information changes.
  2. Coverage and IDV changes (OD, TP, Comprehensive, add-ons, deductibles, NCB).
  3. Ownership and usage changes.
  4. Claims and risk-related disclosures.
- Keep **Machine Learning at the core** (unified binary classification comparing **Logistic Regression**, **Random Forest**, and **XGBoost**) — never hardcoded scores or LLM-generated risk scores.
- Maintain strict separation between:
  - **ML Risk Probability** (predictive model)
  - **SHAP Explainability** (model-associated contributing factors, not causal claims)
  - **Deterministic Business Rules Engine** (mandatory checks & coverage conflicts)
  - **Workflow Routing** (no auto-approval even for Low risk; mandatory failures move to `BLOCKED_ON_HOLD`)
- Track **immutable amendment versions**, historical risk assessments, manual PDF attachments (no OCR/AI parsing in MVP), and **append-only audit logs**.
- Support controlled **periodic model retraining** requiring Auditor/Manager approval before deployment.

---

## Architecture Summary

- **Frontend:** React + TypeScript + Tailwind CSS (Vite) — single shared dashboard shell adapted for 3 roles (`Policy Administrator`, `Underwriter`, `Auditor / Manager`).
- **Backend:** Python 3.12 + FastAPI + Pydantic v2 + SQLAlchemy 2.0 + JWT/RBAC.
- **Database:** PostgreSQL (+ Alembic migrations).
- **ML Pipeline:** Decoupled offline package in `backend/ml/` (`pandas`, `NumPy`, `scikit-learn`, `XGBoost`, `SHAP`, `Joblib`).
- **Document Storage:** Local filesystem (`storage/documents/`) for validated manual PDF inspection only.

See [docs/architecture/SYSTEM_ARCHITECTURE.md](docs/architecture/SYSTEM_ARCHITECTURE.md) for architecture diagrams and workflow sequences.

---

## Documentation Index

| Document | Purpose |
| --- | --- |
| [PROJECT_DOCUMENTATION.md](PROJECT_DOCUMENTATION.md) | Central source of truth (scope, DB schema, data strategy, ML plan, API design, limitations) |
| [PROJECT_CHECKLIST.md](PROJECT_CHECKLIST.md) | Milestone-by-milestone progress checklist (Completed / In Progress / Pending / Blocked) |
| [DECISIONS.md](DECISIONS.md) | Architecture Decision Records (`ADR-001` – `ADR-011`) |
| [CHANGELOG.md](CHANGELOG.md) | Record of significant project changes per milestone |
| [BACKEND_GUIDE.md](BACKEND_GUIDE.md) | Windows/PowerShell setup for Python, `backend/.venv`, PostgreSQL, FastAPI & ML |
| [FRONTEND_GUIDE.md](FRONTEND_GUIDE.md) | Setup for Node.js, Vite + React + TypeScript + Tailwind CSS |
| [docs/architecture/SYSTEM_ARCHITECTURE.md](docs/architecture/SYSTEM_ARCHITECTURE.md) | Mermaid architecture, amendment workflow, versioning & retraining diagrams |
| [docs/DEMO_SCENARIOS.md](docs/DEMO_SCENARIOS.md) | End-to-end demo credentials, startup commands & 4 realistic Indian motor scenarios |
| [docs/data/DATA_SOURCES_AND_ASSUMPTIONS.md](docs/data/DATA_SOURCES_AND_ASSUMPTIONS.md) | Tier 1 IRDAI/MoRTH/IMT baselines, public dataset limitations & synthetic assumptions |
| [docs/data/EDA_REPORT.md](docs/data/EDA_REPORT.md) | Exploratory data analysis report & 4 charts |
| [docs/ml/MODEL_EVALUATION_REPORT.md](docs/ml/MODEL_EVALUATION_REPORT.md) | 3-model comparison, subgroup & unseen-holdout metrics, calibration, thresholds & SHAP |
| [datasets/README.md](datasets/README.md) | Data directory layout, source hierarchy, provenance tags & realism caveats |

---

## Local Environment Prerequisites

| Tool | Detected Status | Notes |
| --- | --- | --- |
| Python `3.12.8` | Installed | Virtualenv `backend/.venv` will be created in Milestone 1 |
| Node.js `v22.15.1` / npm `10.9.2` | Installed | Frontend scaffolded in Milestone 4 |
| Git `2.55.0.windows.5` | Installed | Workspace not yet initialized as a git repo |
| **PostgreSQL** | **Not installed** | Required before **Milestone 3 (Backend)** |
| `xgboost`, `shap`, `alembic`, `psycopg[binary]`, `pytest` | Not installed | Will be installed into `backend/.venv` |

---

## Milestone Roadmap

| Milestone | Scope | Status |
| --- | --- | --- |
| Milestone 0 | Workspace inspection, architecture, directory structure & docs | **Completed** |
| Milestone 1 | Data engineering (public research, synthetic data, validation, EDA) | **Completed** |
| Milestone 2 | Machine Learning (LR, RF, XGBoost, subgroup eval, SHAP, registry) | **Completed** |
| Milestone 3 | Backend (PostgreSQL-first FastAPI, RBAC, rules engine, PDFs, retraining) | **Completed** *(verified on live PG 17.5)* |
| Milestone 4 | Frontend (React + TS + Tailwind dashboards & workflows) | **Completed** |
| Milestone 5 | Integration, end-to-end testing & demo scenarios | **Completed** |

---

## Quick-Start

See [docs/DEMO_SCENARIOS.md](docs/DEMO_SCENARIOS.md) for the full 3-role walkthrough, demo credentials, and startup commands. Full backend/frontend guides are in [BACKEND_GUIDE.md](BACKEND_GUIDE.md) and [FRONTEND_GUIDE.md](FRONTEND_GUIDE.md).
