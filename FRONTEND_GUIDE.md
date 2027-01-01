# FRONTEND GUIDE

**Project:** Insurance Policy Change Impact and Risk Prediction  
**Stack:** React 18 + TypeScript + Tailwind CSS 3 (Vite 6) + React Router 6 + Recharts + Lucide  
**Current Status (Milestone 4):** **Implemented & Built** (`npx tsc --noEmit` and `npm run build` pass cleanly; `frontend/dist/` built in 7.47s). Live end-to-end integration verification happens in **Milestone 5**.

---

## 1. Prerequisites

| Prerequisite | Status | Notes |
| --- | --- | --- |
| Node.js `v22.15.1` | Installed | Meets Vite & React 18/19 requirements |
| npm `10.9.2` | Installed | Default package manager |
| FastAPI Backend running on `:8000` | Pending (Milestone 3) | Required for live API connectivity |

---

## 2. Planned Directory Layout

```text
frontend/
├── package.json              # Created in Milestone 4
└── src/
    ├── components/           # Shared UI components (badges, charts, modals, tables)
    ├── pages/                # Role dashboards, policy list, amendment wizard, review, audit
    ├── layouts/              # Single shared dashboard shell with role-based navigation
    ├── services/             # Typed API client & domain service functions
    ├── hooks/                # Reusable React hooks (auth, pagination, async queries)
    ├── context/              # AuthContext / session state
    └── types/                # TypeScript interfaces matching FastAPI Pydantic schemas
```

---

## 3. Environment Configuration *(Planned — Milestone 4)*

Vite exposes only variables prefixed with `VITE_` to browser code. Configure in `.env` (or `frontend/.env.local`):

```text
VITE_API_BASE_URL=http://localhost:8000/api/v1
```

**Never** place secrets, JWT signing keys, or database credentials in any `VITE_*` variable.

---

## 4. Installation & Commands *(Implemented — Milestone 4)*

Run from the `frontend/` directory:

```powershell
cd frontend
npm install          # Installs React 18, TS, Vite 6, Tailwind 3, Recharts, Lucide
npm run dev          # Starts Vite dev server at http://127.0.0.1:5173
npm run typecheck    # Runs tsc --noEmit
npm run build        # Runs tsc -b && vite build -> frontend/dist/
npm run preview      # Serves the production build locally
```

---

## 5. Planned Role-Based UI Structure

One cohesive enterprise insurance dashboard layout adapting navigation, KPIs, and actions by authenticated role:

- **Policy Administrator:** Policy CRUD, amendment submission wizard (with preliminary ML risk check), supporting PDF upload, resubmission/versioning, status tracking.
- **Underwriter:** Assigned review queue (simplified LOW, standard MEDIUM, priority HIGH, blocked rule alerts), SHAP risk factor panel, manual PDF viewer/download, approve/reject/request-info actions.
- **Auditor / Manager:** Portfolio risk distribution & trend charts, historical decisions, append-only audit log explorer, configurable Low/Medium/High risk thresholds, ML model performance & subgroup metrics, retraining approval/rollback console.

**Important UX Principles:**
- Clearly display ML risk probability, risk tier, and mandatory business-rule violations as **separate indicators**.
- Clearly label SHAP drivers as **model-associated contributing factors** (not causal explanations).
- Clearly indicate that **no automatic approval** occurs even for Low-risk amendments.

---

## 6. API Connectivity & CORS

- Backend allows `http://localhost:5173` via `CORS_ORIGINS` in `.env`.
- Protected routes check JWT session state for UX navigation; authoritative access control is enforced by the FastAPI backend.

---

## 7. Troubleshooting

| Issue | Likely Cause | Fix |
| --- | --- | --- |
| Network / CORS error calling API | Backend not running or `CORS_ORIGINS` mismatch | Confirm FastAPI runs on `:8000` and `CORS_ORIGINS` includes `http://localhost:5173` |
| `VITE_API_BASE_URL` is `undefined` | Variable missing `VITE_` prefix or dev server not restarted | Define `VITE_API_BASE_URL` in `frontend/.env.local` and restart `npm run dev` |
| `401 Unauthorized` loop | Expired JWT token | Clear local session and sign in again |
| TypeScript build failures | Schema drift between backend and `src/types/` | Update TypeScript interfaces to match current FastAPI OpenAPI schema |

---

## 8. PDF OCR Inspection Panel (Phase 2)

- On **Amendment Submit (`AmendmentSubmitPage`)**, `POLICY_ADMIN` can choose a document type (`RC_COPY`, `NCB_CERTIFICATE`, `PREVIOUS_POLICY`, `FORM_29_30`, `CLAIM_DISCLOSURE`, `CNG_ENDORSEMENT`, `SUPPORTING_PDF`) when attaching an optional PDF. Uploads automatically queue local PyMuPDF + Tesseract OCR on the backend.
- On **Amendment Detail (`AmendmentDetailPage`)**, each uploaded PDF displays OCR status, extraction mode (`NATIVE_TEXT` / `TESSERACT_OCR` / `HYBRID`), overall confidence, advisory warning count, and human verification status (`UNVERIFIED` / `VERIFIED` / `FLAGGED_MISMATCH`).
- Expand **Inspect OCR** to view advisory discrepancy warnings, extracted Indian motor fields, raw text, **Re-run OCR** (`POLICY_ADMIN` / `UNDERWRITER`), and **Mark Verified / Flag Mismatch** controls (`UNDERWRITER` / `AUDITOR_MANAGER`).
