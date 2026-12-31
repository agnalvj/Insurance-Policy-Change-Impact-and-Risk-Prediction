# System Architecture — Agnal

**Project:** Insurance Policy Change Impact and Risk Prediction – Agnal  
**Status:** Architecture Finalised (Milestone 0) — Implementation Pending (Milestones 1–5)

---

## 1. Architectural Style

Agnal follows a **modular monolith backend** architecture with a **decoupled offline ML pipeline** and a **single-page React + TypeScript frontend**:

- **Frontend (`frontend/`):** React + TypeScript + Tailwind CSS SPA using one shared dashboard shell with role-specific navigation, metrics, and actions (`Policy Administrator`, `Underwriter`, `Auditor / Manager`).
- **Backend (`backend/app/`):** FastAPI layered architecture (`api` → `services` → `repositories` → `models`) using Pydantic v2 schemas, SQLAlchemy 2.0 ORM, JWT authentication, and RBAC.
- **Database (`PostgreSQL`):** Primary transactional store for policies, versioned amendments, immutable risk assessments, deterministic rule evaluations, outcome observation records, document metadata, model registry entries, and append-only audit logs.
- **Document Storage (`storage/documents/`):** Local validated PDF storage for manual underwriter inspection (no OCR or AI extraction in MVP).
- **Machine Learning (`backend/ml/`):** Reproducible, offline training, evaluation, calibration, SHAP explainability, and versioned model registry (`Joblib` artifacts + metadata JSON). The backend loads the currently approved active model read-only for inference.

---

## 2. High-Level Component Architecture

```mermaid
flowchart TD
    UI["React + TypeScript + Tailwind SPA (Shared Role-Based Dashboard)"]
    API["FastAPI Backend (REST /api/v1 + JWT & RBAC)"]
    SVC_POL["Policy & Amendment Service (Versioning)"]
    SVC_ML["Prediction & Explainability Service (SHAP)"]
    SVC_RULE["Business Rules Engine (Deterministic Checks)"]
    SVC_REC["Hybrid Recommendation & Workflow Router"]
    SVC_DOC["PDF Document Service (Manual Inspection Only)"]
    SVC_GOV["Governance & Audit Service (Thresholds + Retraining)"]
    DB[("PostgreSQL Database")]
    STORE[("Local PDF Storage (storage/documents/)")]
    REG[("Model Registry & Joblib Artifacts (backend/ml/)")]
    PIPE["Offline ML Pipeline (Data Prep, Train, Eval, Calibrate)"]

    UI -->|"HTTPS JSON + JWT"| API
    API --> SVC_POL
    API --> SVC_ML
    API --> SVC_RULE
    API --> SVC_REC
    API --> SVC_DOC
    API --> SVC_GOV

    SVC_POL --> DB
    SVC_RULE --> DB
    SVC_REC --> DB
    SVC_GOV --> DB
    SVC_DOC --> DB
    SVC_DOC --> STORE
    SVC_ML --> REG
    SVC_ML --> DB
    SVC_GOV -->|"Reads metrics / updates active version"| REG
    PIPE -->|"Registers candidate models (never auto-deploys)"| REG
```

---

## 3. Amendment Lifecycle & Hybrid Recommendation Workflow

ML risk prediction, explainability, mandatory business rules, and workflow routing are strictly decoupled. **ML never makes the final approval decision**, and **LOW risk never triggers automatic approval**.

```mermaid
flowchart TD
    START["1. Policy Administrator Creates Amendment Draft"]
    PRELIM["2. Preliminary ML Risk Assessment (Non-Final)"]
    RULES["3. Mandatory Validation & Business Rules Engine"]
    DOCS["4. Supporting PDF Upload (If Required, Manual Inspection)"]
    FINAL["5. Final ML Risk Assessment + SHAP Factor Attribution"]
    HYBRID["6. Hybrid Recommendation Engine (ML + SHAP + Rules)"]
    GATE{"Mandatory Rule Violation?"}
    HOLD["BLOCKED_ON_HOLD (Correction or Authorised Review)"]
    TIER{"ML Risk Tier (Auditor-Configured Thresholds)"}
    LOW["LOW: Simplified Processing Queue (No Auto-Approval)"]
    MED["MEDIUM: Underwriter Review Queue"]
    HIGH["HIGH: Priority Underwriter Review & Detailed Assessment"]
    UW["7. Underwriter Decision (Approve / Reject / Request Info)"]
    OBS["8. Outcome Observation Window (Policy Expiry + 90-Day Lag)"]

    START --> PRELIM
    PRELIM --> RULES
    RULES --> DOCS
    DOCS --> FINAL
    FINAL --> HYBRID
    HYBRID --> GATE
    GATE -->|"Yes (Mandatory Fail)"| HOLD
    HOLD -->|"Resubmitted as New Version"| PRELIM
    GATE -->|"No (Mandatory Pass)"| TIER
    TIER -->|"prob <= low_max"| LOW
    TIER -->|"low_max < prob <= med_max"| MED
    TIER -->|"prob > med_max"| HIGH
    LOW --> UW
    MED --> UW
    HIGH --> UW
    UW --> OBS
```

### Separation of Concerns

| Layer | Responsibility | Must NOT Do |
| --- | --- | --- |
| **ML Model** | Estimate probability (0–100%) of `adverse_outcome` | Make final approval/rejection decisions or override rules |
| **Explainability (SHAP)** | Show top contributing associations (risk-increasing & risk-decreasing) | Claim causal relationships |
| **Business Rules Engine** | Enforce mandatory IRDAI/policy checks & detect coverage conflicts | Produce fake ML probabilities or silently ignore failures |
| **Recommendation Engine** | Combine ML tier + SHAP drivers + rule flags into actionable recommendations | Hide rule violations behind a low ML score |
| **Workflow Router** | Assign queue status (`BLOCKED_ON_HOLD`, `SIMPLIFIED_QUEUE`, `UNDERWRITER_REVIEW`, `PRIORITY_REVIEW`) | Auto-approve policies |

---

## 4. Amendment Versioning Sequence

Every correction creates an **immutable new version**; historical versions and risk assessments are never overwritten.

```mermaid
sequenceDiagram
    actor PA as Policy Administrator
    participant API as FastAPI Backend
    participant ML as Prediction Service (Active Model vX)
    participant RULE as Business Rules Engine
    participant DB as PostgreSQL

    PA->>API: Submit Amendment (Creates Version 1)
    API->>RULE: Evaluate mandatory & conflict rules
    RULE-->>API: Rule results (e.g., BLOCKED_ON_HOLD or PASS)
    API->>ML: Run final prediction + SHAP (using active model vX)
    ML-->>API: Probability, risk tier, factor attributions, model_version
    API->>DB: Insert amendment_version v1, risk_assessment, rule_evaluations, audit_log
    API-->>PA: Return assessment + recommendations + status

    Note over PA,DB: Later correction after info request or rule failure
    PA->>API: Correct & Resubmit Amendment (Creates Version 2)
    API->>RULE: Re-evaluate rules on Version 2
    API->>ML: Run new prediction + SHAP (records current active model version)
    API->>DB: Insert amendment_version v2 & NEW risk_assessment (v1 preserved intact)
    API-->>PA: Return v2 assessment + version diff / history
```

---

## 5. Controlled Model Retraining Governance

The system **never** automatically retrains when a new outcome is recorded.

```mermaid
flowchart LR
    OUT["1. Collect Recorded Outcomes"]
    MAT["2. Verify Observation Window Maturity (Exclude Pending)"]
    PREP["3. Prepare Eligible Dataset (Policy-Level + Time Split)"]
    TRAIN["4. Train Candidate Models (LR, RF, XGBoost)"]
    EVAL["5. Evaluate Overall, Vehicle Type, Category & Unseen Templates"]
    CMP["6. Compare Candidate vs Deployed Model"]
    APPROVE{"7. Auditor / Manager Approval?"}
    DEPLOY["8. Promote Candidate to Active Model"]
    KEEP["Retain Current Active Model"]
    ROLL["9. Preserve Older Versions for Rollback"]

    OUT --> MAT --> PREP --> TRAIN --> EVAL --> CMP --> APPROVE
    APPROVE -->|"Approved"| DEPLOY --> ROLL
    APPROVE -->|"Rejected"| KEEP
```

---

## 6. Policy-Level Risk Aggregation

Individual amendment probabilities are **never summed**. Policy-level risk summarises amendment history via:

1. **Noisy-OR combined probability (illustrative independence baseline):** `1 - Π(1 - p_i)` over active/latest-version amendments (bounded in `[0, 1]`). Clearly labelled as a heuristic summary assuming conditional independence.
2. **Peak amendment risk:** `max(p_i)` across the policy's amendments.
3. **Latest amendment risk & trend:** Chronological risk progression over amendment dates for trend charts.

---

## 7. Security & Audit Boundaries

- **Authentication:** JWT access/refresh tokens + bcrypt/argon2 password hashing (no plain-text storage, no public self-registration).
- **Authorisation:** Server-side FastAPI RBAC dependencies enforce role permissions on every endpoint; frontend route guards are UX conveniences only.
- **Immutability:** `risk_assessments`, `amendment_versions`, and `audit_logs` are append-only.
- **Threshold changes:** Updating Low/Medium/High boundaries requires `AUDITOR_MANAGER` role and writes an audit record capturing previous values, new values, user, timestamp, and reason.
- **PDF uploads:** Strict MIME/extension/magic-byte check, file size cap, UUID-based server filenames (no path traversal), authenticated streaming download only.
