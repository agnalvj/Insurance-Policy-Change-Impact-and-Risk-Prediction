# BACKEND & ML GUIDE — Agnal

**Project:** Insurance Policy Change Impact and Risk Prediction – Agnal  
**OS / Shell Target:** Windows 10/11 (PowerShell 5.1+)  
**Current Status (Milestone 0):** Directory structure created; **no backend or ML code exists yet.** Commands marked *(Planned)* become runnable in Milestones 1–3.

---

## 1. Current Machine Environment Status

| Prerequisite | Status | Notes |
| --- | --- | --- |
| Python `3.12.8` | Installed | `C:\Program Files\Python312\python.exe` |
| `pip 26.3` / `uv 0.11.13` / `venv` | Installed | Ready for creating `backend/.venv` |
| PostgreSQL (`psql` / `pg_ctl`) | **Missing** | Required before Milestone 3 (Backend) |
| Docker | **Missing** | Optional alternative; not required if PostgreSQL is installed locally |
| Project-local `backend/.venv` | **Installed** | Python `3.12.8` virtual environment created in Milestone 1 |
| `pandas`, `numpy`, `scikit-learn`, `xgboost`, `shap`, `alembic`, `psycopg`, `pytest`, `matplotlib`, `seaborn` | **Installed** | Installed inside `backend/.venv` via `backend/requirements.txt` |

---

## 2. Create Python Virtual Environment (Milestone 1+)

Run from the repository root in PowerShell:

```powershell
python -m venv backend\.venv
.\backend\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
```

If PowerShell blocks script activation, run:

```powershell
Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned
```

---

## 3. Dependency Installation *(Planned — Milestones 1–3)*

`backend/requirements.txt` will be created in Milestone 1 (data + ML packages) and extended in Milestone 3 (database/migration/auth packages):

```powershell
pip install -r backend\requirements.txt
```

Planned core packages:
- **ML & Data:** `pandas`, `numpy`, `scikit-learn`, `xgboost`, `shap`, `joblib`, `matplotlib`, `seaborn`
- **API & Validation:** `fastapi`, `uvicorn[standard]`, `pydantic`, `pydantic-settings`, `python-multipart`, `email-validator`
- **Database & Migrations:** `SQLAlchemy>=2.0`, `alembic`, `psycopg[binary]`
- **Security:** `PyJWT`, `bcrypt` (or `argon2-cffi`), `python-dotenv`
- **Testing & Quality:** `pytest`, `httpx`, `ruff`

---

## 4. Environment Configuration

Copy the template and fill in local values (never commit `.env`):

```powershell
Copy-Item .env.example .env
```

Generate a strong local JWT secret:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Update `DATABASE_URL`, `JWT_SECRET_KEY`, and local demo user passwords in `.env`.

---

## 5. PostgreSQL Setup & Live Verification

### Installed Local User-Space Setup (No Admin Required)
Official EnterpriseDB **PostgreSQL 17.5** portable binaries are installed in `%LOCALAPPDATA%\PostgreSQL\17` with a SCRAM-SHA-256 cluster initialized in `%LOCALAPPDATA%\PostgreSQL\17\data` and local `.env` configured (gitignored). Manage it anytime with:
```powershell
powershell -ExecutionPolicy Bypass -File scripts\start_postgres.ps1
powershell -ExecutionPolicy Bypass -File scripts\stop_postgres.ps1
```

### Option A — Quick Install via `winget` (Administrator PowerShell)
```powershell
winget install --id PostgreSQL.PostgreSQL.17 -e
```

### Option B — Official Windows Installer
1. Install **PostgreSQL 16 or 17** for Windows from https://www.postgresql.org/download/windows/ (include `pgAdmin` and Command Line Tools).
2. Add the PostgreSQL `bin` folder (e.g. `C:\Program Files\PostgreSQL\17\bin`) to your user `PATH` if `psql` is not recognised.
3. Verify installation in a new PowerShell window:
   ```powershell
   psql --version
   ```

### Configure `.env` & Run Automated Verifier
```powershell
Copy-Item .env.example .env
# Edit .env to set your PostgreSQL password in DATABASE_URL and a strong JWT_SECRET_KEY:
# DATABASE_URL=postgresql+psycopg://postgres:<YOUR_PASSWORD>@localhost:5432/agnal_insurance_risk

# Automatically creates main + test DBs, runs Alembic upgrade head, verifies JSONB columns,
# seeds demo scenarios, and runs API + E2E pytest suites against live PostgreSQL:
backend\.venv\Scripts\python.exe -m scripts.verify_postgres
```

---

## 6. Database Migrations & Demo Seeding *(Implemented — Milestone 3)*

From the **repository root** with `backend\.venv` active (once PostgreSQL is installed and `.env` configured):

```powershell
backend\.venv\Scripts\python.exe -m alembic -c backend\alembic.ini upgrade head
backend\.venv\Scripts\python.exe -m backend.app.core.seed_demo_users
```

Default local demo accounts (override via `.env` — never reuse in production):
- **Policy Administrator:** `policy.admin@agnal.in` / `AgnalAdmin@123`
- **Underwriter:** `underwriter@agnal.in` / `AgnalUW@123`
- **Auditor / Manager:** `auditor.manager@agnal.in` / `AgnalAudit@123`

---

## 7. Running the FastAPI Server *(Implemented — Milestone 3)*

From the **repository root**:

```powershell
backend\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --reload --host 127.0.0.1 --port 8000
```

Endpoints:
- API base URL: `http://127.0.0.1:8000/api/v1`
- OpenAPI / Swagger UI: `http://127.0.0.1:8000/docs`
- Health check: `http://127.0.0.1:8000/api/v1/health`

---

## 8. Running ML Pipeline Commands *(Milestone 1 Runnable; Milestone 2 Planned)*

Run from the repository root with `backend\.venv\Scripts\python.exe` (or active venv):

```powershell
# Milestone 1 — Data Engineering (Runnable now)
backend\.venv\Scripts\python.exe -m backend.ml.data.generate_synthetic_data
backend\.venv\Scripts\python.exe -m backend.ml.data.validate_data
backend\.venv\Scripts\python.exe -m backend.ml.data.eda_report
# Milestone 2 — ML Training, Comparison, SHAP & Registry (Runnable now)
backend\.venv\Scripts\python.exe -m backend.ml.training.train_models
```

---

## 9. Running Tests *(Milestones 1–2 Runnable)*

```powershell
backend\.venv\Scripts\python.exe -m pytest backend/tests/ -v
```

---

## 10. Troubleshooting

| Issue | Likely Cause | Fix |
| --- | --- | --- |
| `psql: command not found` | PostgreSQL not installed or not on `PATH` | Install PostgreSQL 16/17 and add its `bin\` directory to `PATH` |
| `OperationalError: connection refused` | PostgreSQL service stopped or wrong port | Start the Windows PostgreSQL service and confirm port `5432` |
| `ModuleNotFoundError` | Wrong Python interpreter active | Activate `.\backend\.venv\Scripts\Activate.ps1` and verify `where python` |
| `ExecutionPolicy` error activating venv | Windows PowerShell restricted script policy | Run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` |
| `401 Unauthorized` on API calls | Missing/expired JWT or wrong `JWT_SECRET_KEY` | Re-authenticate via `/api/v1/auth/login` and verify `.env` matches running server |
| PDF upload rejected | Invalid extension/MIME, non-PDF magic bytes, or > `MAX_PDF_SIZE_MB` | Upload a valid PDF within the configured size cap (no OCR/AI parsing in MVP) |
