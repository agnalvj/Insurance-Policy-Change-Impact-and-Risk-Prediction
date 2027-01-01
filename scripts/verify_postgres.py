"""Automated live PostgreSQL verification script.

Usage (from repo root, after installing PostgreSQL and configuring .env):
    backend\\.venv\\Scripts\\python.exe -m scripts.verify_postgres

Steps performed:
1. Reads DATABASE_URL from .env / environment and verifies it uses postgresql+psycopg://.
2. Connects to the maintenance 'postgres' DB, prints server version, and ensures
   both main DB and '<db>_test' DB exist.
3. Runs Alembic `upgrade head` against DATABASE_URL.
4. Verifies all 15 tables (14 core + alembic_version) exist and JSON columns use native jsonb.
5. Seeds demo scenarios idempotently via `scripts.seed_demo_scenarios`.
6. Runs backend API & E2E pytest suites against TEST_DATABASE_URL pointing at '<db>_test'.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import make_url

from backend.app.core.config import get_settings

EXPECTED_TABLES = {
    "alembic_version",
    "amendment_documents",
    "amendment_versions",
    "amendments",
    "audit_logs",
    "document_ocr_extractions",
    "model_registry",
    "outcome_records",
    "password_reset_tokens",
    "policies",
    "risk_assessments",
    "risk_threshold_configs",
    "rule_evaluations",
    "underwriter_reviews",
    "users",
}

EXPECTED_JSONB_COLUMNS = [
    ("amendment_versions", "payload_snapshot"),
    ("risk_assessments", "shap_increasing"),
    ("risk_assessments", "shap_decreasing"),
    ("risk_assessments", "recommendations"),
    ("risk_assessments", "thresholds_used"),
    ("rule_evaluations", "details"),
    ("model_registry", "metrics"),
    ("model_registry", "default_thresholds"),
    ("audit_logs", "before_state"),
    ("audit_logs", "after_state"),
    ("document_ocr_extractions", "extracted_fields"),
    ("document_ocr_extractions", "discrepancies"),
]


def _ensure_database_exists(maint_url_str: str, db_name: str) -> str:
    eng = create_engine(maint_url_str, isolation_level="AUTOCOMMIT", future=True)
    try:
        with eng.connect() as conn:
            ver = conn.execute(text("SELECT version()")).scalar_one()
            exists = conn.execute(
                text("SELECT 1 FROM pg_database WHERE datname = :name"),
                {"name": db_name},
            ).scalar_one_or_none()
            if not exists:
                safe_name = db_name.replace('"', '""')
                conn.execute(text(f'CREATE DATABASE "{safe_name}"'))
                print(f"[CREATED] Database '{db_name}'")
            else:
                print(f"[EXISTS] Database '{db_name}'")
            return str(ver)
    finally:
        eng.dispose()


def main() -> None:
    repo_root = Path(__file__).resolve().parents[1]
    settings = get_settings()
    db_url = make_url(settings.DATABASE_URL)

    if not db_url.drivername.startswith("postgresql+psycopg"):
        print(
            f"[ERROR] DATABASE_URL must use 'postgresql+psycopg://', got '{db_url.drivername}'.\n"
            "Configure .env from .env.example before running this verifier."
        )
        sys.exit(1)

    main_db = db_url.database or "motor_insurance_risk"
    test_db = f"{main_db}_test"
    maint_url = db_url.set(database="postgres")
    test_url = db_url.set(database=test_db)

    print("1) Connecting to PostgreSQL maintenance DB...")
    try:
        version_str = _ensure_database_exists(maint_url.render_as_string(hide_password=False), main_db)
        _ensure_database_exists(maint_url.render_as_string(hide_password=False), test_db)
    except Exception as exc:
        print(f"[ERROR] Unable to connect to PostgreSQL: {exc}")
        sys.exit(1)
    print(f"   Server: {version_str}")

    main_env = {**os.environ, "DATABASE_URL": db_url.render_as_string(hide_password=False)}

    print("\n2) Running Alembic migrations (`upgrade head`)...")
    mig = subprocess.run(
        [sys.executable, "-m", "alembic", "-c", "backend/alembic.ini", "upgrade", "head"],
        cwd=str(repo_root),
        env=main_env,
        capture_output=True,
        text=True,
    )
    if mig.returncode != 0:
        print(mig.stdout, mig.stderr)
        sys.exit(mig.returncode)
    print("   Alembic upgrade head: OK")

    print("\n3) Verifying schema tables and native PostgreSQL JSONB columns...")
    eng = create_engine(db_url.render_as_string(hide_password=False), future=True)
    try:
        tables = set(inspect(eng).get_table_names())
        missing = sorted(EXPECTED_TABLES - tables)
        if missing:
            print(f"[ERROR] Missing tables: {missing}")
            sys.exit(1)
        print(f"   Tables verified: {len(tables)} (all 14 core + alembic_version)")

        with eng.connect() as conn:
            for tbl, col in EXPECTED_JSONB_COLUMNS:
                dtype = conn.execute(
                    text(
                        "SELECT data_type FROM information_schema.columns "
                        "WHERE table_schema = 'public' AND table_name = :tbl AND column_name = :col"
                    ),
                    {"tbl": tbl, "col": col},
                ).scalar_one_or_none()
                if dtype != "jsonb":
                    print(f"[ERROR] Column {tbl}.{col} expected 'jsonb', got '{dtype}'")
                    sys.exit(1)
        print(f"   Native JSONB columns verified: {len(EXPECTED_JSONB_COLUMNS)}/{len(EXPECTED_JSONB_COLUMNS)}")
    finally:
        eng.dispose()

    print("\n4) Seeding demo scenarios idempotently into PostgreSQL...")
    seed = subprocess.run(
        [sys.executable, "-m", "scripts.seed_demo_scenarios"],
        cwd=str(repo_root),
        env=main_env,
        capture_output=True,
        text=True,
    )
    if seed.returncode != 0:
        print(seed.stdout, seed.stderr)
        sys.exit(seed.returncode)
    seed_out = json.loads(seed.stdout)
    print(f"   Seed totals: {seed_out['totals']}")

    print(f"\n5) Running API & E2E pytest suites against live PostgreSQL '{test_db}'...")
    test_env = {**os.environ, "TEST_DATABASE_URL": test_url.render_as_string(hide_password=False)}
    tst = subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "backend/tests/test_backend_api.py",
            "backend/tests/test_e2e_scenarios.py",
            "-v",
        ],
        cwd=str(repo_root),
        env=test_env,
    )
    if tst.returncode != 0:
        sys.exit(tst.returncode)

    print("\n[SUCCESS] Live PostgreSQL verification passed completely!")


if __name__ == "__main__":
    main()
