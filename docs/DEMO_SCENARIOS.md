# End-to-End Demo Scenarios Guide

**Project:** Insurance Policy Change Impact and Risk Prediction  
**Purpose:** Walk through all three user roles, core workflows, ML/SHAP outputs, deterministic business-rule enforcement, versioning, manual PDF handling, and governance features.

> **Database Note:** The application targets **PostgreSQL** (`DATABASE_URL=postgresql+psycopg://...`). Once PostgreSQL is installed locally, run Alembic + the demo seeder against PostgreSQL. For an immediate local demo before installing PostgreSQL, you may temporarily point `DATABASE_URL` to a local SQLite file (e.g., `sqlite:///./motor_risk_demo.db`) — **do not** commit `.db` files.

---

## 1. Local Demo Credentials (Seeded via `.env` / defaults)

| Role | Email | Password | Primary Capabilities |
| --- | --- | --- | --- |
| **Policy Administrator** | `policy.admin@motorrisk.in` | `MotorAdmin@123` | Policy CRUD, Amendment Wizard + live Preliminary ML preview, PDF upload, resubmissions |
| **Underwriter** | `underwriter@motorrisk.in` | `MotorUW@123` | Prioritised queue, ML/SHAP inspection, manual PDF download, Approve / Reject / Request Info, outcomes |
| **Auditor / Manager** | `auditor.manager@motorrisk.in` | `MotorAudit@123` | Analytics, Audit Logs, Risk Threshold editor (audited), ML Registry, subgroup metrics, retraining check, deploy/rollback |

*Public self-registration is intentionally disabled.*

---

## 2. Starting the Full Stack Locally (Windows PowerShell)

```powershell
# Terminal 1 — Seed demo data & start FastAPI backend
backend\.venv\Scripts\python.exe -m alembic -c backend\alembic.ini upgrade head
backend\.venv\Scripts\python.exe -m scripts.seed_demo_scenarios
backend\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --reload --host 127.0.0.1 --port 8000

# Terminal 2 — Start React frontend
cd frontend
npm run dev
```

Open **`http://127.0.0.1:5173`** and sign in with any role above (quick-fill buttons are provided on the login screen).

---

## 3. Four Seeded Demonstration Scenarios

### Scenario A — Routine Low-Friction Update (`POL-DEMO-CAR-01`, Maruti Suzuki Swift, Mumbai Zone A)
- **Category:** `VEHICLE_INFO` (`REG_DETAIL_UPDATE`) with complete supporting documents (`1/1`).
- **What to Demonstrate:**
  - Mandatory Indian Motor Tariff checks **PASS**.
  - ML risk score comes live from **XGBoost `v1.0.0`** with SHAP factors (association-not-causation disclaimer shown).
  - **No automatic approval** — even when routed to `SIMPLIFIED_QUEUE` (`LOW`), a human underwriter must sign off.

### Scenario B — Mandatory Rule Block & Immutable Versioning (`POL-DEMO-CAR-02`, Hyundai Creta, Bengaluru Zone A)
- **Category:** `CLAIMS_RISK` (`NEWLY_DISCLOSED_CLAIM`).
- **v1:** Discloses a new prior OD claim while retaining `25%` NCB and `0/2` supporting PDFs.
  - Deterministic rule **`RULE_NCB_CLAIM_CONFLICT`** fails → amendment placed in **`BLOCKED_ON_HOLD`**.
  - Underwriter **cannot approve** v1 (`409 Conflict` enforced server-side and disabled in UI).
- **v2:** Policy Administrator corrects NCB to `0%` (GR-27) and attaches supporting docs (`2/2`).
  - v1 and its ML risk assessment remain **preserved immutably**.
  - Open **Side-by-Side Version Comparison** (`v1` vs `v2`) to inspect exact field diffs, mandatory failure drop (`≥1 → 0`), and risk shift.
  - Underwriter manually reviews and approves v2.

### Scenario C — GR-17 Delayed Ownership Transfer Near Expiry (`POL-DEMO-TW-01`, Royal Enfield Classic 350, Pune Zone A)
- **Category:** `OWNERSHIP_USAGE` (`OWNERSHIP_TRANSFER`), 28 days delay (`> 14-day GR-17 window`), interstate RTO zone shift, `0/3` docs uploaded, near policy expiry.
- **What to Demonstrate:**
  - Advisory warnings trigger `REQUEST_SUPPORTING_DOCUMENTS` and `REQUEST_ADDITIONAL_INFO`.
  - Appears near the top of the **Underwriter Review Queue**.
  - SHAP panel clearly highlights risk-increasing statistical associations (missing docs, GR-17 delay, near expiry, zone change).

### Scenario D — Non-Additive Policy Risk & Late-Reported Outcome (`POL-DEMO-TW-02`, Honda Activa 6G, Kochi Zone B)
- **Multi-amendment policy:** `VEHICLE_INFO` (`RTO_CORRECTION`) + `COVERAGE_IDV` (`IDV_UPWARD_REVISION`, +23% IDV spike).
- **What to Demonstrate:**
  - Open **Policy Detail** page to view the **Noisy-OR combined policy risk** (`1 − Π(1 − pᵢ)`), peak risk, and Recharts chronological **Policy-Level Risk Trend Chart** (never simple addition!).
  - Inspect the matured **late-reported `ADVERSE` claim-dispute outcome** recorded 34 days post policy expiry (inside the 90-day reporting lag window), contrasting with `PENDING` (`NULL`) outcomes on active 2025–2026 policies.

---

## 4. Auditor / Manager Governance Walkthrough
1. Open **Risk Thresholds** → adjust `low_max` / `medium_max` with a justification reason → verify new version becomes `ACTIVE` and historical row is preserved.
2. Open **ML Model Governance** → inspect **Overall**, `PRIVATE_CAR` vs `TWO_WHEELER`, all **4 amendment categories**, and **Unseen Holdout Templates** tables + synthetic validity disclaimer.
3. Click **Check Retraining Readiness** → confirms `auto_deployed: false` and excludes `PENDING` outcomes.
4. Open **Audit Logs** → inspect append-only JSON before/after diffs for every login, policy, amendment version, PDF upload, review decision, outcome update, threshold change, and governance action.
