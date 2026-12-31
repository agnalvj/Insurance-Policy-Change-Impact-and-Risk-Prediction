"""Milestone 5 end-to-end demo scenario, CORS, JWT security, PDF safety & rollback tests."""

from __future__ import annotations

import math
import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from backend.app.core.config import get_settings
from backend.app.core.database import Base, create_engine_for_url, get_db
from backend.app.core.security import create_refresh_token
from backend.app.main import app
from backend.app.models.entities import ModelRegistryRecord, Policy
from scripts.seed_demo_scenarios import seed_demo_scenarios


@pytest.fixture()
def e2e_ctx(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    custom_db_url = os.getenv("TEST_DATABASE_URL")
    db_url = custom_db_url or f"sqlite:///{tmp_path / 'e2e_motor_risk.db'}"
    eng = create_engine_for_url(db_url)
    Session = sessionmaker(autocommit=False, autoflush=False, bind=eng, future=True)
    if custom_db_url:
        Base.metadata.drop_all(bind=eng)
    Base.metadata.create_all(bind=eng)

    settings = get_settings()
    pdf_dir = tmp_path / "pdfs"
    pdf_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(settings, "PDF_STORAGE_DIR", str(pdf_dir))
    monkeypatch.setattr("backend.app.services.retraining_service._save_registry_index", lambda idx: None)

    with Session() as db:
        summary = seed_demo_scenarios(db)

    def _override_db():
        db = Session()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_db
    client = TestClient(app)
    try:
        yield client, Session, settings, pdf_dir, summary
    finally:
        app.dependency_overrides.clear()
        if custom_db_url:
            Base.metadata.drop_all(bind=eng)
        eng.dispose()


def _login(client: TestClient, email: str, password: str) -> dict[str, str]:
    r = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_demo_scenario_seeder_end_to_end(e2e_ctx) -> None:
    client, Session, s, _, summary = e2e_ctx
    assert summary["totals"]["policies"] == 4
    assert summary["totals"]["amendments"] == 5
    assert summary["totals"]["amendment_versions"] == 6

    au_h = _login(client, s.DEMO_AUDITOR_EMAIL, s.DEMO_AUDITOR_PASSWORD)
    dash = client.get("/api/v1/analytics/dashboard", headers=au_h).json()
    assert dash["total_policies"] == 4
    assert dash["active_model_version"] == "v1.0.0"

    # Re-running seeder must be idempotent
    with Session() as db:
        second = seed_demo_scenarios(db)
        assert second["totals"] == summary["totals"]
        pol_d = db.query(Policy).filter(Policy.policy_number == "POL-DEMO-TW-02").one()
        pol_d_id = pol_d.id

    # Verify Scenario D Noisy-OR policy risk aggregation
    rs = client.get(f"/api/v1/policies/{pol_d_id}/risk-summary", headers=au_h).json()
    assert rs["amendment_count"] == 2
    probs = [pt["risk_probability"] for pt in rs["trend"]]
    expected = 1.0 - math.prod(1.0 - p for p in probs)
    assert math.isclose(rs["noisy_or_risk_probability"], expected, abs_tol=1e-4)

    # Verify Scenario B preserved immutable v1 (blocked) & v2 (approved)
    amds = client.get("/api/v1/amendments", headers=au_h).json()
    scen_b = [a for a in amds if a["current_version_number"] == 2][0]
    detail_b = client.get(f"/api/v1/amendments/{scen_b['id']}", headers=au_h).json()
    assert len(detail_b["versions"]) == 2
    assert detail_b["versions"][0]["workflow_status_at_submission"] == "BLOCKED_ON_HOLD"
    assert detail_b["versions"][0]["risk_assessments"][0]["model_version"] == "v1.0.0"
    assert detail_b["workflow_status"] == "APPROVED"


def test_cors_allows_frontend_origin_and_blocks_untrusted(e2e_ctx) -> None:
    client, _, _, _, _ = e2e_ctx
    for allowed_origin in ("http://localhost:5173", "http://127.0.0.1:5173"):
        ok = client.options(
            "/api/v1/auth/login",
            headers={"Origin": allowed_origin, "Access-Control-Request-Method": "POST"},
        )
        assert ok.status_code == 200
        assert ok.headers.get("access-control-allow-origin") == allowed_origin

    blocked = client.options(
        "/api/v1/auth/login",
        headers={"Origin": "http://evil.example.com", "Access-Control-Request-Method": "POST"},
    )
    assert "access-control-allow-origin" not in blocked.headers


def test_jwt_tampering_and_role_boundaries(e2e_ctx) -> None:
    client, _, s, _, _ = e2e_ctx
    # Tampered token rejected
    assert client.get("/api/v1/auth/me", headers={"Authorization": "Bearer invalid.jwt.token"}).status_code == 401
    # Refresh token cannot be used as access token
    fake_access = create_refresh_token(1)
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {fake_access}"}).status_code == 401

    pa_h = _login(client, s.DEMO_POLICY_ADMIN_EMAIL, s.DEMO_POLICY_ADMIN_PASSWORD)
    uw_h = _login(client, s.DEMO_UNDERWRITER_EMAIL, s.DEMO_UNDERWRITER_PASSWORD)
    # Policy admin cannot access underwriter queue or rollback models
    assert client.get("/api/v1/underwriter/queue", headers=pa_h).status_code == 403
    assert client.post("/api/v1/models/v1.0.0/rollback", json={"reason": "No auth test"}, headers=pa_h).status_code == 403
    # Underwriter cannot update thresholds or approve model deployment
    assert client.post("/api/v1/thresholds", json={"low_max": 0.2, "medium_max": 0.5, "reason": "No auth"}, headers=uw_h).status_code == 403
    assert client.post("/api/v1/models/v1.0.0/approve-deploy", json={"reason": "No auth"}, headers=uw_h).status_code == 403


def test_pdf_path_traversal_filename_sanitized(e2e_ctx) -> None:
    client, _, s, pdf_dir, _ = e2e_ctx
    pa_h = _login(client, s.DEMO_POLICY_ADMIN_EMAIL, s.DEMO_POLICY_ADMIN_PASSWORD)
    amds = client.get("/api/v1/amendments", headers=pa_h).json()
    amd_id = amds[0]["id"]

    pdf_bytes = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF"
    up = client.post(
        f"/api/v1/amendments/{amd_id}/versions/1/documents",
        files={"file": ("../../etc/passwd.pdf", pdf_bytes, "application/pdf")},
        data={"document_type": "RC_COPY"},
        headers=pa_h,
    )
    assert up.status_code == 201, up.text
    assert "/" not in up.json()["original_filename"]
    assert "\\" not in up.json()["original_filename"]
    stored_files = list(pdf_dir.glob("*.pdf"))
    assert len(stored_files) == 1
    assert stored_files[0].parent.resolve() == pdf_dir.resolve()


def test_model_rollback_and_reactivate_governance(e2e_ctx) -> None:
    client, Session, s, _, _ = e2e_ctx
    au_h = _login(client, s.DEMO_AUDITOR_EMAIL, s.DEMO_AUDITOR_PASSWORD)
    models = client.get("/api/v1/models", headers=au_h).json()
    archived = [m for m in models if m["status"] == "ARCHIVED"]
    assert len(archived) >= 1
    target_v = archived[0]["model_version"]

    # Roll back from v1.0.0 to archived candidate
    rb1 = client.post(
        f"/api/v1/models/{target_v}/rollback",
        json={"reason": "Testing governance rollback to archived RF/LR candidate"},
        headers=au_h,
    )
    assert rb1.status_code == 200
    assert rb1.json()["status"] == "ACTIVE"

    # Roll back to v1.0.0
    rb2 = client.post(
        "/api/v1/models/v1.0.0/rollback",
        json={"reason": "Restoring primary XGBoost v1.0.0 after rollback drill"},
        headers=au_h,
    )
    assert rb2.status_code == 200
    assert rb2.json()["status"] == "ACTIVE"

    with Session() as db:
        active_rows = db.query(ModelRegistryRecord).filter(ModelRegistryRecord.status == "ACTIVE").all()
        assert len(active_rows) == 1
        assert active_rows[0].model_version == "v1.0.0"

    logs = client.get("/api/v1/audit-logs?entity_type=model_registry", headers=au_h).json()
    assert sum(1 for entry in logs if entry["action"] == "MODEL_ROLLED_BACK") >= 2
