"""Comprehensive Milestone 3 FastAPI integration tests (DB, Auth, RBAC, ML, Rules, PDF, Governance).

Uses an isolated temporary SQLite database by default (or `TEST_DATABASE_URL` when set
to a live PostgreSQL instance), temporary PDF storage directory, and mocked registry
index writes so real `backend/ml/registry/registry_index.json` is never mutated.
"""

from __future__ import annotations

import math
import os
from datetime import date, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from backend.app.core.config import get_settings
from backend.app.core.database import Base, create_engine_for_url, get_db
from backend.app.core.seed_demo_users import seed_database
from backend.app.main import app
from backend.app.models.entities import User


@pytest.fixture()
def api_ctx(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    custom_db_url = os.getenv("TEST_DATABASE_URL")
    db_url = custom_db_url or f"sqlite:///{tmp_path / 'test_motor_risk.db'}"
    test_engine = create_engine_for_url(db_url)
    TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=test_engine, future=True)
    if custom_db_url:
        Base.metadata.drop_all(bind=test_engine)
    Base.metadata.create_all(bind=test_engine)

    # Isolate PDF storage directory
    settings = get_settings()
    pdf_dir = tmp_path / "pdfs"
    pdf_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(settings, "PDF_STORAGE_DIR", str(pdf_dir))

    # Prevent governance rollback/deploy tests from modifying real registry_index.json on disk
    monkeypatch.setattr("backend.app.services.retraining_service._save_registry_index", lambda idx: None)

    with TestingSession() as db:
        seed_database(db)

    def _override_get_db():
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_get_db
    client = TestClient(app)
    try:
        yield client, TestingSession, settings
    finally:
        app.dependency_overrides.clear()
        if custom_db_url:
            Base.metadata.drop_all(bind=test_engine)
        test_engine.dispose()


def _login(client: TestClient, email: str, password: str) -> dict[str, str]:
    r = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    token = r.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def _sample_policy_payload(policy_number: str = "POL-TEST-0001") -> dict:
    start = date(2025, 1, 1)
    expiry = date(2025, 12, 31)
    return {
        "policy_number": policy_number,
        "vehicle_category": "PRIVATE_CAR",
        "make": "Maruti Suzuki",
        "model": "Swift",
        "variant": "ZXi",
        "segment": "Hatchback",
        "fuel_type": "PETROL",
        "cubic_capacity": 1197,
        "vehicle_age_years": 2.4,
        "registration_number": "MH-01-CD-4821",
        "rto_city": "Mumbai",
        "rto_state": "Maharashtra",
        "rto_zone": "ZONE_A",
        "owner_name": "Ananya Deshmukh",
        "owner_age_years": 34,
        "policy_type": "COMPREHENSIVE",
        "policy_start_date": start.isoformat(),
        "policy_expiry_date": expiry.isoformat(),
        "policy_tenure_years": 1,
        "ex_showroom_price_inr": 830000.0,
        "current_idv_inr": 581000.0,
        "current_ncb_pct": 20,
        "voluntary_deductible_inr": 0,
        "addon_count": 1,
        "prior_claim_count": 0,
        "claim_free_years": 1,
        "od_premium_inr": 15200.0,
        "tp_premium_inr": 3416.0,
        "total_premium_inr": 21966.88,
        "data_provenance": "synthetic",
    }


def test_health_and_no_self_registration(api_ctx) -> None:
    client, _, _ = api_ctx
    r = client.get("/api/v1/health")
    assert r.status_code == 200
    assert r.json()["active_model_version"] == "v1.0.0"

    reg = client.post("/api/v1/auth/register", json={"email": "x@y.com", "password": "Password123"})
    assert reg.status_code == 404


def test_auth_bcrypt_refresh_and_password_reset(api_ctx) -> None:
    client, Session, settings = api_ctx
    with Session() as db:
        user = db.query(User).filter(User.email == settings.DEMO_POLICY_ADMIN_EMAIL.lower()).one()
        assert user.password_hash != settings.DEMO_POLICY_ADMIN_PASSWORD
        assert user.password_hash.startswith("$2")

    # Bad password
    bad = client.post(
        "/api/v1/auth/login",
        json={"email": settings.DEMO_POLICY_ADMIN_EMAIL, "password": "WrongPassword"},
    )
    assert bad.status_code == 401

    # Valid login + refresh + /me
    login_r = client.post(
        "/api/v1/auth/login",
        json={"email": settings.DEMO_POLICY_ADMIN_EMAIL, "password": settings.DEMO_POLICY_ADMIN_PASSWORD},
    )
    assert login_r.status_code == 200
    toks = login_r.json()
    headers = {"Authorization": f"Bearer {toks['access_token']}"}
    me = client.get("/api/v1/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["role"] == "POLICY_ADMIN"

    ref = client.post("/api/v1/auth/refresh", json={"refresh_token": toks["refresh_token"]})
    assert ref.status_code == 200

    # Password reset flow
    req = client.post("/api/v1/auth/password-reset/request", json={"email": settings.DEMO_POLICY_ADMIN_EMAIL})
    assert req.status_code == 200
    raw_token = req.json()["dev_reset_token"]
    assert raw_token is not None

    conf = client.post(
        "/api/v1/auth/password-reset/confirm",
        json={"token": raw_token, "new_password": "NewSecurePassword@99"},
    )
    assert conf.status_code == 200

    # Reusing same token fails
    reuse = client.post(
        "/api/v1/auth/password-reset/confirm",
        json={"token": raw_token, "new_password": "AnotherPassword@99"},
    )
    assert reuse.status_code == 400

    # Login with new password succeeds
    new_login = client.post(
        "/api/v1/auth/login",
        json={"email": settings.DEMO_POLICY_ADMIN_EMAIL, "password": "NewSecurePassword@99"},
    )
    assert new_login.status_code == 200


def test_rbac_enforcement_across_roles(api_ctx) -> None:
    client, _, s = api_ctx
    pa_h = _login(client, s.DEMO_POLICY_ADMIN_EMAIL, s.DEMO_POLICY_ADMIN_PASSWORD)
    uw_h = _login(client, s.DEMO_UNDERWRITER_EMAIL, s.DEMO_UNDERWRITER_PASSWORD)
    au_h = _login(client, s.DEMO_AUDITOR_EMAIL, s.DEMO_AUDITOR_PASSWORD)

    # Unauthenticated blocked
    assert client.get("/api/v1/policies").status_code == 401
    # Policy admin cannot update thresholds or view full audit logs
    assert client.post("/api/v1/thresholds", json={"low_max": 0.2, "medium_max": 0.5, "reason": "Unauthorized"}, headers=pa_h).status_code == 403
    assert client.get("/api/v1/audit-logs", headers=pa_h).status_code == 403
    # Underwriter cannot create policies
    assert client.post("/api/v1/policies", json=_sample_policy_payload("POL-DENY-1"), headers=uw_h).status_code == 403
    # Auditor cannot create policies or submit reviews
    assert client.post("/api/v1/policies", json=_sample_policy_payload("POL-DENY-2"), headers=au_h).status_code == 403
    # Auditor can read audit logs
    assert client.get("/api/v1/audit-logs", headers=au_h).status_code == 200


def test_full_amendment_workflow_versioning_rules_policy_risk_pdf_review_outcome(api_ctx) -> None:
    client, _, s = api_ctx
    pa_h = _login(client, s.DEMO_POLICY_ADMIN_EMAIL, s.DEMO_POLICY_ADMIN_PASSWORD)
    uw_h = _login(client, s.DEMO_UNDERWRITER_EMAIL, s.DEMO_UNDERWRITER_PASSWORD)
    au_h = _login(client, s.DEMO_AUDITOR_EMAIL, s.DEMO_AUDITOR_PASSWORD)

    # 1. Create policy
    pol_r = client.post("/api/v1/policies", json=_sample_policy_payload("POL-FLOW-100"), headers=pa_h)
    assert pol_r.status_code == 201, pol_r.text
    policy_id = pol_r.json()["id"]

    # 2. Preliminary ML risk assessment (real XGBoost + SHAP)
    clean_payload = {
        "amendment_category": "VEHICLE_INFO",
        "amendment_subtype": "REG_DETAIL_UPDATE",
        "amendment_effective_date": "2025-05-10",
        "field_change_count": 1,
        "required_docs_count": 1,
        "docs_uploaded_count": 1,
        "amendment_submission_channel": "BRANCH_OPS",
    }
    pre_r = client.post(
        "/api/v1/amendments/preliminary-assess",
        json={"policy_id": policy_id, "payload": clean_payload},
        headers=pa_h,
    )
    assert pre_r.status_code == 200, pre_r.text
    pre = pre_r.json()
    assert pre["assessment"]["model_version"] == "v1.0.0"
    assert 0.0 <= pre["assessment"]["risk_probability"] <= 1.0
    assert "NOT causal" in pre["assessment"]["explanation_disclaimer"]
    assert pre["projected_workflow_status"] in ("SIMPLIFIED_QUEUE", "UNDERWRITER_REVIEW", "PRIORITY_UNDERWRITER_REVIEW")
    assert pre["projected_workflow_status"] != "APPROVED"

    # 3. Submit clean amendment (must NEVER auto-approve)
    amd1_r = client.post(
        "/api/v1/amendments",
        json={"policy_id": policy_id, "payload": clean_payload, "change_summary": "Routine reg update"},
        headers=pa_h,
    )
    assert amd1_r.status_code == 201, amd1_r.text
    amd1 = amd1_r.json()
    assert amd1["workflow_status"] != "APPROVED"
    amd1_id = amd1["id"]
    p1 = amd1["latest_risk_probability"]

    # 4. Submit amendment with MANDATORY RULE FAILURE (NCB vs newly disclosed claim)
    blocked_payload = {
        "amendment_category": "CLAIMS_RISK",
        "amendment_subtype": "NEWLY_DISCLOSED_CLAIM",
        "amendment_effective_date": "2025-07-01",
        "proposed_ncb_pct": 20,
        "newly_disclosed_claim_flag": 1,
        "prior_claim_count_delta": 1,
        "field_change_count": 3,
        "required_docs_count": 2,
        "docs_uploaded_count": 0,
        "amendment_submission_channel": "BROKER_PORTAL",
    }
    amd2_r = client.post(
        "/api/v1/amendments",
        json={"policy_id": policy_id, "payload": blocked_payload, "change_summary": "Late claim disclosure"},
        headers=pa_h,
    )
    assert amd2_r.status_code == 201
    amd2 = amd2_r.json()
    assert amd2["has_mandatory_failure"] is True
    assert amd2["workflow_status"] == "BLOCKED_ON_HOLD"
    amd2_id = amd2["id"]
    v1_ra = amd2["versions"][0]["risk_assessments"][0]

    # Underwriter CANNOT approve while mandatory failure stands
    bad_app = client.post(
        f"/api/v1/amendments/{amd2_id}/reviews",
        json={"decision": "APPROVED", "comments": "Attempt override"},
        headers=uw_h,
    )
    assert bad_app.status_code == 409

    # 5. Upload PDF (valid passes, invalid rejected, oversized rejected)
    valid_pdf = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF"
    up_ok = client.post(
        f"/api/v1/amendments/{amd2_id}/versions/1/documents",
        files={"file": ("claim_letter.pdf", valid_pdf, "application/pdf")},
        data={"document_type": "CLAIM_DISCLOSURE"},
        headers=pa_h,
    )
    assert up_ok.status_code == 201, up_ok.text
    doc_id = up_ok.json()["id"]

    # Download authenticated
    dl = client.get(f"/api/v1/documents/{doc_id}/download", headers=uw_h)
    assert dl.status_code == 200
    assert dl.content.startswith(b"%PDF-")

    # Reject non-PDF magic bytes
    bad_pdf = client.post(
        f"/api/v1/amendments/{amd2_id}/versions/1/documents",
        files={"file": ("fake.pdf", b"not-a-pdf-file", "application/pdf")},
        headers=pa_h,
    )
    assert bad_pdf.status_code == 400

    # Reject oversized PDF (> 10 MB)
    huge_pdf = b"%PDF-1.4\n" + (b"0" * (10 * 1024 * 1024 + 100))
    big_r = client.post(
        f"/api/v1/amendments/{amd2_id}/versions/1/documents",
        files={"file": ("huge.pdf", huge_pdf, "application/pdf")},
        headers=pa_h,
    )
    assert big_r.status_code == 413

    # 6. Resubmit Version 2 fixing mandatory NCB conflict — v1 preserved immutably!
    fixed_payload = {**blocked_payload, "proposed_ncb_pct": 0, "docs_uploaded_count": 2}
    v2_r = client.post(
        f"/api/v1/amendments/{amd2_id}/versions",
        json={"payload": fixed_payload, "change_summary": "Reset NCB to 0% per GR-27 and attached docs"},
        headers=pa_h,
    )
    assert v2_r.status_code == 201, v2_r.text
    v2 = v2_r.json()
    assert v2["version_number"] == 2
    assert v2["workflow_status_at_submission"] != "BLOCKED_ON_HOLD"

    detail = client.get(f"/api/v1/amendments/{amd2_id}", headers=uw_h).json()
    assert len(detail["versions"]) == 2
    assert detail["versions"][0]["risk_assessments"][0]["risk_probability"] == v1_ra["risk_probability"]
    p2 = detail["latest_risk_probability"]

    cmp_r = client.get(f"/api/v1/amendments/{amd2_id}/versions/1/compare/2", headers=uw_h)
    assert cmp_r.status_code == 200
    assert cmp_r.json()["from_mandatory_failures"] >= 1
    assert cmp_r.json()["to_mandatory_failures"] == 0

    # 7. Policy-level non-additive risk summary (Noisy-OR)
    rs = client.get(f"/api/v1/policies/{policy_id}/risk-summary", headers=au_h)
    assert rs.status_code == 200
    rs_j = rs.json()
    expected_noisy_or = 1.0 - (1.0 - p1) * (1.0 - p2)
    assert math.isclose(rs_j["noisy_or_risk_probability"], expected_noisy_or, abs_tol=1e-4)
    assert len(rs_j["trend"]) == 2

    # 8. Underwriter approves v2 cleanly
    rev_ok = client.post(
        f"/api/v1/amendments/{amd2_id}/reviews",
        json={"decision": "APPROVED", "comments": "Verified NCB reset and supporting PDF manually."},
        headers=uw_h,
    )
    assert rev_ok.status_code == 201

    # 9. Outcome window enforcement
    out_get = client.get(f"/api/v1/amendments/{amd1_id}/outcomes", headers=uw_h).json()
    assert out_get["outcome_status"] == "PENDING"
    assert out_get["adverse_outcome"] is None

    obs_end = date.fromisoformat(out_get["observation_end_date"])
    early_close = client.patch(
        f"/api/v1/outcomes/{out_get['id']}",
        json={
            "outcome_status": "NO_ADVERSE",
            "claim_dispute_flag": 0,
            "amendment_rejection_reversal_flag": 0,
            "material_admin_inconsistency_flag": 0,
            "outcome_recorded_date": (obs_end - timedelta(days=10)).isoformat(),
        },
        headers=uw_h,
    )
    assert early_close.status_code == 400

    # Late-reported adverse dispute allowed and recorded
    adv_close = client.patch(
        f"/api/v1/outcomes/{out_get['id']}",
        json={
            "outcome_status": "ADVERSE",
            "claim_dispute_flag": 1,
            "amendment_rejection_reversal_flag": 0,
            "material_admin_inconsistency_flag": 0,
            "outcome_recorded_date": (date(2025, 12, 31) + timedelta(days=20)).isoformat(),
            "notes": "Late claim dispute filed during 90-day post-expiry lag.",
        },
        headers=uw_h,
    )
    assert adv_close.status_code == 200
    assert adv_close.json()["is_late_reported"] is True
    assert adv_close.json()["adverse_outcome"] == 1

    # 10. Auditor governance: threshold update (audited) + retraining check + rollback/deploy
    th_r = client.post(
        "/api/v1/thresholds",
        json={"low_max": 0.20, "medium_max": 0.45, "reason": "Quarterly calibration review"},
        headers=au_h,
    )
    assert th_r.status_code == 201
    assert th_r.json()["low_max"] == 0.2

    dash = client.get("/api/v1/analytics/dashboard", headers=au_h).json()
    assert dash["active_thresholds"] == {"low_max": 0.2, "medium_max": 0.45}
    assert dash["total_amendments"] == 2
    assert dash["total_versions"] == 3

    rt = client.post("/api/v1/models/retrain", json={"reason": "Check readiness"}, headers=au_h).json()
    assert rt["auto_deployed"] is False
    assert rt["ready_for_candidate_training"] is False

    aud_logs = client.get("/api/v1/audit-logs", headers=au_h).json()
    actions = {a["action"] for a in aud_logs}
    assert "RISK_THRESHOLDS_UPDATED" in actions
    assert "AMENDMENT_VERSION_SUBMITTED" in actions
    assert "UNDERWRITER_REVIEW_APPROVED" in actions
    assert "DOCUMENT_UPLOADED" in actions
    assert "OUTCOME_RECORD_UPDATED" in actions
    assert "MODEL_RETRAIN_REQUESTED" in actions
