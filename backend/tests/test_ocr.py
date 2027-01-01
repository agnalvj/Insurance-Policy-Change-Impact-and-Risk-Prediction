"""Phase 2 local advisory PDF OCR tests (PyMuPDF + Tesseract + Pillow).

Covers:
1. Native digital PDF text extraction (`NATIVE_TEXT`) with Indian motor field parsing.
2. Image-only scanned PDF processed by real Tesseract OCR (`TESSERACT_OCR`).
3. Advisory cross-check discrepancies with strict ML / rule isolation.
4. Malformed stub PDF graceful failure handling (upload succeeds, OCR records FAILED).
5. Append-only re-run history, human verification, audit logging, and RBAC.
"""

from __future__ import annotations

import io
import os
from datetime import date
from pathlib import Path

import pymupdf
import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw, ImageFont
from sqlalchemy.orm import sessionmaker

from backend.app.core.config import get_settings
from backend.app.core.database import Base, create_engine_for_url, get_db
from backend.app.core.seed_demo_users import seed_database
from backend.app.main import app


@pytest.fixture()
def ocr_ctx(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    custom_db_url = os.getenv("TEST_DATABASE_URL")
    db_url = custom_db_url or f"sqlite:///{tmp_path / 'test_ocr.db'}"
    test_engine = create_engine_for_url(db_url)
    TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=test_engine, future=True)
    if custom_db_url:
        Base.metadata.drop_all(bind=test_engine)
    Base.metadata.create_all(bind=test_engine)

    settings = get_settings()
    pdf_dir = tmp_path / "ocr_pdfs"
    pdf_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(settings, "PDF_STORAGE_DIR", str(pdf_dir))
    monkeypatch.setattr(settings, "OCR_ENABLED", True)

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
        yield client, settings
    finally:
        app.dependency_overrides.clear()
        if custom_db_url:
            Base.metadata.drop_all(bind=test_engine)
        test_engine.dispose()


def _login(client: TestClient, email: str, password: str) -> dict[str, str]:
    r = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _create_policy_and_amendment(
    client: TestClient, pa_h: dict[str, str], policy_number: str = "POL-OCR-100"
) -> tuple[int, dict]:
    pol_r = client.post(
        "/api/v1/policies",
        json={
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
            "policy_start_date": date(2025, 1, 1).isoformat(),
            "policy_expiry_date": date(2025, 12, 31).isoformat(),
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
        },
        headers=pa_h,
    )
    assert pol_r.status_code == 201, pol_r.text
    policy_id = pol_r.json()["id"]

    amd_r = client.post(
        "/api/v1/amendments",
        json={
            "policy_id": policy_id,
            "payload": {
                "amendment_category": "VEHICLE_INFO",
                "amendment_subtype": "REG_DETAIL_UPDATE",
                "amendment_effective_date": "2025-05-10",
                "field_change_count": 1,
                "required_docs_count": 1,
                "docs_uploaded_count": 1,
                "amendment_submission_channel": "BRANCH_OPS",
            },
            "change_summary": "OCR test amendment",
        },
        headers=pa_h,
    )
    assert amd_r.status_code == 201, amd_r.text
    return policy_id, amd_r.json()


def _make_native_pdf_bytes(lines: list[str]) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    y = 72
    for line in lines:
        page.insert_text((50, y), line, fontsize=12)
        y += 22
    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes


def _make_scanned_image_pdf_bytes(lines: list[str]) -> bytes:
    img = Image.new("RGB", (1800, 1200), color="white")
    draw = ImageDraw.Draw(img)
    win_font = Path(r"C:\Windows\Fonts\arial.ttf")
    if win_font.exists():
        font = ImageFont.truetype(str(win_font), 40)
    else:
        font = ImageFont.load_default(size=36)

    y = 90
    for line in lines:
        draw.text((80, y), line, fill="black", font=font)
        y += 80

    png_buf = io.BytesIO()
    img.save(png_buf, format="PNG")
    png_bytes = png_buf.getvalue()

    doc = pymupdf.open()
    page = doc.new_page(width=595, height=400)
    page.insert_image(page.rect, stream=png_bytes)
    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes


def test_native_pdf_ocr_extraction_matching_policy(ocr_ctx) -> None:
    client, s = ocr_ctx
    pa_h = _login(client, s.DEMO_POLICY_ADMIN_EMAIL, s.DEMO_POLICY_ADMIN_PASSWORD)
    uw_h = _login(client, s.DEMO_UNDERWRITER_EMAIL, s.DEMO_UNDERWRITER_PASSWORD)
    _, amd = _create_policy_and_amendment(client, pa_h)

    pdf_bytes = _make_native_pdf_bytes(
        [
            "Motor Insurance Policy Schedule",
            "Policy Number: POL-OCR-100",
            "Registration Number: MH-01-CD-4821",
            "Owner Name: Ananya Deshmukh",
            "Fuel Type: PETROL",
            "Insured Declared Value (IDV): Rs. 5,81,000",
            "No Claim Bonus (NCB): 20%",
        ]
    )
    up = client.post(
        f"/api/v1/amendments/{amd['id']}/versions/1/documents",
        files={"file": ("policy_schedule.pdf", pdf_bytes, "application/pdf")},
        data={"document_type": "PREVIOUS_POLICY"},
        headers=pa_h,
    )
    assert up.status_code == 201, up.text
    doc_id = up.json()["id"]

    ocr = client.get(f"/api/v1/documents/{doc_id}/ocr", headers=uw_h)
    assert ocr.status_code == 200, ocr.text
    data = ocr.json()
    assert data["status"] == "COMPLETED"
    assert data["extraction_mode"] == "NATIVE_TEXT"
    assert data["ocr_pages_count"] == 0
    assert data["extracted_fields"]["policy_number"]["value"] == "POL-OCR-100"
    assert data["extracted_fields"]["registration_number"]["value"] == "MH-01-CD-4821"
    assert data["extracted_fields"]["idv_inr"]["value"] == 581000.0
    assert data["extracted_fields"]["ncb_pct"]["value"] == 20
    assert data["extracted_fields"]["fuel_type"]["value"] == "PETROL"
    warnings = [d for d in data["discrepancies"] if d["severity"] == "WARNING"]
    assert len(warnings) == 0


def test_scanned_image_pdf_tesseract_ocr(ocr_ctx) -> None:
    client, s = ocr_ctx
    pa_h = _login(client, s.DEMO_POLICY_ADMIN_EMAIL, s.DEMO_POLICY_ADMIN_PASSWORD)
    uw_h = _login(client, s.DEMO_UNDERWRITER_EMAIL, s.DEMO_UNDERWRITER_PASSWORD)
    _, amd = _create_policy_and_amendment(client, pa_h, policy_number="POL-OCR-200")

    pdf_bytes = _make_scanned_image_pdf_bytes(
        [
            "Motor Insurance RC Copy",
            "Policy Number: POL-OCR-200",
            "Registration Number: MH-01-CD-4821",
            "Fuel Type: PETROL",
            "IDV: Rs. 581000",
            "NCB: 20%",
        ]
    )
    up = client.post(
        f"/api/v1/amendments/{amd['id']}/versions/1/documents",
        files={"file": ("scanned_rc.pdf", pdf_bytes, "application/pdf")},
        data={"document_type": "RC_COPY"},
        headers=pa_h,
    )
    assert up.status_code == 201, up.text
    doc_id = up.json()["id"]

    ocr = client.get(f"/api/v1/documents/{doc_id}/ocr", headers=uw_h)
    assert ocr.status_code == 200, ocr.text
    data = ocr.json()
    assert data["status"] == "COMPLETED", data
    assert data["extraction_mode"] == "TESSERACT_OCR"
    assert data["ocr_pages_count"] == 1
    assert data["overall_confidence"] is not None and data["overall_confidence"] > 0.5
    assert data["extracted_fields"]["registration_number"]["value"] == "MH-01-CD-4821"
    assert data["extracted_fields"]["policy_number"]["value"] == "POL-OCR-200"
    assert data["extracted_fields"]["ncb_pct"]["value"] == 20
    assert data["extracted_fields"]["idv_inr"]["value"] == 581000.0


def test_advisory_discrepancies_do_not_mutate_ml_or_rules(ocr_ctx) -> None:
    client, s = ocr_ctx
    pa_h = _login(client, s.DEMO_POLICY_ADMIN_EMAIL, s.DEMO_POLICY_ADMIN_PASSWORD)
    uw_h = _login(client, s.DEMO_UNDERWRITER_EMAIL, s.DEMO_UNDERWRITER_PASSWORD)
    _, amd = _create_policy_and_amendment(client, pa_h, policy_number="POL-OCR-300")
    orig_prob = amd["latest_risk_probability"]
    orig_rules = amd["versions"][0]["rule_evaluations"]

    pdf_bytes = _make_native_pdf_bytes(
        [
            "Previous Policy Certificate",
            "Policy Number: POL-OCR-300",
            "Registration Number: DL-01-AB-9999",
            "IDV: Rs. 9,50,000",
            "NCB: 50%",
            "Fuel Type: PETROL",
        ]
    )
    up = client.post(
        f"/api/v1/amendments/{amd['id']}/versions/1/documents",
        files={"file": ("mismatch_policy.pdf", pdf_bytes, "application/pdf")},
        data={"document_type": "PREVIOUS_POLICY"},
        headers=pa_h,
    )
    assert up.status_code == 201
    doc_id = up.json()["id"]

    data = client.get(f"/api/v1/documents/{doc_id}/ocr", headers=uw_h).json()
    codes = {d["code"] for d in data["discrepancies"]}
    assert "OCR_REG_NUMBER_MISMATCH" in codes
    assert "OCR_NCB_MISMATCH" in codes
    assert "OCR_IDV_DEVIATION" in codes

    # Strictly verify ML risk probability and rule evaluations were NOT modified
    after_amd = client.get(f"/api/v1/amendments/{amd['id']}", headers=uw_h).json()
    assert after_amd["latest_risk_probability"] == orig_prob
    assert after_amd["versions"][0]["rule_evaluations"] == orig_rules


def test_malformed_pdf_fails_ocr_gracefully(ocr_ctx) -> None:
    client, s = ocr_ctx
    pa_h = _login(client, s.DEMO_POLICY_ADMIN_EMAIL, s.DEMO_POLICY_ADMIN_PASSWORD)
    uw_h = _login(client, s.DEMO_UNDERWRITER_EMAIL, s.DEMO_UNDERWRITER_PASSWORD)
    _, amd = _create_policy_and_amendment(client, pa_h, policy_number="POL-OCR-400")

    stub_pdf = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF"
    up = client.post(
        f"/api/v1/amendments/{amd['id']}/versions/1/documents",
        files={"file": ("stub.pdf", stub_pdf, "application/pdf")},
        headers=pa_h,
    )
    assert up.status_code == 201
    doc_id = up.json()["id"]

    data = client.get(f"/api/v1/documents/{doc_id}/ocr", headers=uw_h).json()
    assert data["status"] == "FAILED"
    assert data["error_message"]


def test_rerun_history_verification_and_rbac(ocr_ctx) -> None:
    client, s = ocr_ctx
    pa_h = _login(client, s.DEMO_POLICY_ADMIN_EMAIL, s.DEMO_POLICY_ADMIN_PASSWORD)
    uw_h = _login(client, s.DEMO_UNDERWRITER_EMAIL, s.DEMO_UNDERWRITER_PASSWORD)
    au_h = _login(client, s.DEMO_AUDITOR_EMAIL, s.DEMO_AUDITOR_PASSWORD)
    _, amd = _create_policy_and_amendment(client, pa_h, policy_number="POL-OCR-500")

    pdf_bytes = _make_native_pdf_bytes(
        [
            "Motor RC Document",
            "Policy Number: POL-OCR-500",
            "Registration Number: MH-01-CD-4821",
            "Fuel Type: PETROL",
            "No Claim Bonus: 20%",
        ]
    )
    up = client.post(
        f"/api/v1/amendments/{amd['id']}/versions/1/documents",
        files={"file": ("rc.pdf", pdf_bytes, "application/pdf")},
        data={"document_type": "RC_COPY"},
        headers=pa_h,
    )
    assert up.status_code == 201
    doc_id = up.json()["id"]

    # Policy Admin cannot verify OCR
    deny = client.post(
        f"/api/v1/documents/{doc_id}/ocr/verify",
        json={"verification_status": "VERIFIED", "verification_notes": "Should be denied"},
        headers=pa_h,
    )
    assert deny.status_code == 403

    # Underwriter verifies run #1
    ver = client.post(
        f"/api/v1/documents/{doc_id}/ocr/verify",
        json={"verification_status": "VERIFIED", "verification_notes": "Matches attached RC copy visually."},
        headers=uw_h,
    )
    assert ver.status_code == 200
    assert ver.json()["verification_status"] == "VERIFIED"

    # Re-run creates immutable run #2 while preserving run #1 in history
    rerun = client.post(f"/api/v1/documents/{doc_id}/ocr/run", headers=uw_h)
    assert rerun.status_code == 201
    assert rerun.json()["run_number"] == 2
    assert rerun.json()["verification_status"] == "UNVERIFIED"

    hist = client.get(f"/api/v1/documents/{doc_id}/ocr/history", headers=au_h).json()
    assert [h["run_number"] for h in hist] == [2, 1]
    assert hist[1]["verification_status"] == "VERIFIED"

    aud = client.get("/api/v1/audit-logs", headers=au_h).json()
    actions = {a["action"] for a in aud}
    assert "DOCUMENT_OCR_COMPLETED" in actions
    assert "DOCUMENT_OCR_VERIFIED" in actions
