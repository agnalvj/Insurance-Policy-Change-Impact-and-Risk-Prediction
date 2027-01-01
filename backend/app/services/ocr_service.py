"""Local advisory PDF OCR service using PyMuPDF (fitz) + Tesseract (pytesseract) + Pillow.

Design principles:
1. Digital-first hybrid pipeline: extracts native embedded text via PyMuPDF first and
   falls back to 300-DPI rasterization + Pillow preprocessing + Tesseract OCR only for
   scanned/image-only pages with sparse native text.
2. Strict separation from ML and mandatory business rules (ADR-006): OCR output and
   cross-check discrepancies are strictly ADVISORY for human inspection. They NEVER
   modify ML risk probabilities, overwrite submitted amendment payloads, or auto-approve/
   auto-reject amendments.
3. Append-only auditability (ADR-008): every extraction run inserts a new immutable
   `document_ocr_extractions` row (`run_number + 1`).
"""

from __future__ import annotations

import re
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from backend.app.core.config import get_settings
from backend.app.models.entities import (
    Amendment,
    AmendmentDocument,
    AmendmentVersion,
    DocumentOcrExtraction,
    Policy,
    User,
)
from backend.app.services.audit_service import record_audit
from backend.app.services.document_service import resolve_pdf_path

VALID_INDIAN_RTO_CODES = {
    "AN", "AP", "AR", "AS", "BH", "BR", "CG", "CH", "DD", "DL", "DN", "GA", "GJ",
    "HP", "HR", "JH", "JK", "KA", "KL", "LA", "LD", "MH", "ML", "MN", "MP", "MZ",
    "NL", "OD", "OR", "PB", "PY", "RJ", "SK", "TN", "TR", "TS", "UK", "UP", "WB",
}

MAX_RAW_TEXT_CHARS = 100_000
LOW_CONFIDENCE_THRESHOLD = 0.70
IDV_DEVIATION_THRESHOLD = 0.10


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _configure_tesseract() -> tuple[Any, Any, str]:
    """Import pymupdf/pytesseract and resolve the local Tesseract executable path."""
    import pymupdf
    import pytesseract

    settings = get_settings()
    candidates: list[str] = []
    if settings.TESSERACT_CMD.strip():
        candidates.append(settings.TESSERACT_CMD.strip())
    which_path = shutil.which("tesseract")
    if which_path:
        candidates.append(which_path)
    win_default = Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe")
    if win_default.exists():
        candidates.append(str(win_default))

    if candidates:
        pytesseract.pytesseract.tesseract_cmd = candidates[0]

    fitz_ver = pymupdf.version[0] if isinstance(pymupdf.version, tuple) else str(pymupdf.version)
    try:
        tess_ver = str(pytesseract.get_tesseract_version())
    except Exception:
        tess_ver = "unavailable"
    engine_version = f"PyMuPDF {fitz_ver} / Tesseract {tess_ver}"
    return pymupdf, pytesseract, engine_version


def _preprocess_page_image(img: Any) -> Any:
    """Apply lightweight Pillow preprocessing to improve OCR accuracy on scans."""
    from PIL import ImageFilter, ImageOps

    gray = ImageOps.grayscale(img)
    contrasted = ImageOps.autocontrast(gray, cutoff=1)
    return contrasted.filter(ImageFilter.SHARPEN)


def _snippet(text: str, start: int, end: int, pad: int = 24) -> str:
    lo = max(0, start - pad)
    hi = min(len(text), end + pad)
    return re.sub(r"\s+", " ", text[lo:hi]).strip()


def _normalize_alnum(value: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", value.upper())


def _normalize_fuel(raw: str) -> str:
    upper = re.sub(r"\s+", " ", raw.upper().strip())
    if "CNG" in upper and "PETROL" in upper:
        return "PETROL/CNG"
    if "LPG" in upper and "PETROL" in upper:
        return "PETROL/LPG"
    if "BI" in upper and "FUEL" in upper:
        return "BI-FUEL"
    if upper == "EV":
        return "ELECTRIC"
    return upper


def extract_pdf_text_and_ocr(pdf_path: Path) -> dict[str, Any]:
    """Run hybrid native-text + Tesseract OCR extraction across pages of a PDF."""
    from PIL import Image

    settings = get_settings()
    fitz, pytesseract, engine_version = _configure_tesseract()

    pdf_doc = fitz.open(str(pdf_path))
    try:
        if pdf_doc.is_encrypted:
            raise ValueError(
                "PDF is password-protected / encrypted and cannot be OCR-processed."
            )
        page_count = int(pdf_doc.page_count)
        if page_count <= 0:
            raise ValueError("PDF contains zero pages.")

        pages_to_process = min(page_count, max(1, int(settings.OCR_MAX_PAGES)))
        page_entries: list[dict[str, Any]] = []
        ocr_pages_count = 0

        for idx in range(pages_to_process):
            page = pdf_doc.load_page(idx)
            native_text = (page.get_text("text") or "").strip()
            compact_len = len(re.sub(r"\s+", "", native_text))

            if compact_len >= int(settings.OCR_MIN_NATIVE_TEXT_CHARS):
                page_entries.append(
                    {
                        "page": idx + 1,
                        "method": "native_text",
                        "confidence": 0.98,
                        "text": native_text,
                    }
                )
            else:
                pix = page.get_pixmap(dpi=int(settings.OCR_DPI), alpha=False)
                pil_img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
                processed_img = _preprocess_page_image(pil_img)

                ocr_cfg = "--oem 3 --psm 6"
                data = pytesseract.image_to_data(
                    processed_img,
                    lang=settings.OCR_LANGUAGE,
                    config=ocr_cfg,
                    timeout=int(settings.OCR_TIMEOUT_SECONDS),
                    output_type=pytesseract.Output.DICT,
                )
                confs: list[float] = []
                for c in data.get("conf", []):
                    try:
                        c_val = int(float(c))
                    except (TypeError, ValueError):
                        continue
                    if c_val >= 0:
                        confs.append(c_val / 100.0)
                mean_conf = round(sum(confs) / len(confs), 4) if confs else 0.0

                ocr_text = pytesseract.image_to_string(
                    processed_img,
                    lang=settings.OCR_LANGUAGE,
                    config=ocr_cfg,
                    timeout=int(settings.OCR_TIMEOUT_SECONDS),
                ).strip()

                ocr_pages_count += 1
                page_entries.append(
                    {
                        "page": idx + 1,
                        "method": "tesseract_ocr",
                        "confidence": mean_conf,
                        "text": ocr_text,
                    }
                )
    finally:
        pdf_doc.close()

    if ocr_pages_count == 0:
        extraction_mode = "NATIVE_TEXT"
    elif ocr_pages_count == len(page_entries):
        extraction_mode = "TESSERACT_OCR"
    else:
        extraction_mode = "HYBRID"

    overall_confidence = (
        round(sum(p["confidence"] for p in page_entries) / len(page_entries), 4)
        if page_entries
        else 0.0
    )

    chunks = [
        f"--- Page {p['page']} ({p['method']}) ---\n{p['text']}"
        for p in page_entries
    ]
    raw_text = "\n\n".join(chunks)[:MAX_RAW_TEXT_CHARS]

    return {
        "engine_name": "pymupdf+tesseract",
        "engine_version": engine_version,
        "extraction_mode": extraction_mode,
        "page_count": page_count,
        "pages_processed": len(page_entries),
        "ocr_pages_count": ocr_pages_count,
        "overall_confidence": overall_confidence,
        "raw_text": raw_text,
        "page_entries": page_entries,
    }


def parse_indian_motor_fields(page_entries: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Extract structured Indian motor-insurance fields using regex heuristics."""
    fields: dict[str, dict[str, Any]] = {}

    def _record(
        key: str,
        value: Any,
        entry: dict[str, Any],
        text: str,
        match: re.Match[str],
    ) -> None:
        if key in fields:
            return
        fields[key] = {
            "value": value,
            "confidence": round(float(entry["confidence"]), 4),
            "page": int(entry["page"]),
            "method": str(entry["method"]),
            "snippet": _snippet(text, match.start(), match.end()),
        }

    reg_pattern = re.compile(
        r"\b([A-Z]{2})[\s\-]?(\d{2})[\s\-]?([A-Z]{1,3})[\s\-]?(\d{4})\b"
    )
    policy_patterns = [
        re.compile(
            r"Policy\s*(?:No\.?|Number|#)\s*[:\-]?\s*([A-Z0-9][A-Z0-9/\-]{4,32})",
            re.IGNORECASE,
        ),
        re.compile(r"\b(POL-[A-Z0-9\-]{4,32})\b", re.IGNORECASE),
    ]
    chassis_pattern = re.compile(
        r"Chassis\s*(?:No\.?|Number)?\s*[:\-]?\s*([A-HJ-NPR-Z0-9]{10,17})",
        re.IGNORECASE,
    )
    engine_pattern = re.compile(
        r"Engine\s*(?:No\.?|Number)?\s*[:\-]?\s*([A-Z0-9]{6,20})",
        re.IGNORECASE,
    )
    idv_pattern = re.compile(
        r"(?:Insured\s+Declared\s+Value(?:\s*\(IDV\))?|IDV)\s*(?:\(INR\)|Rs\.?|INR|₹)?\s*[:\-]?\s*(?:INR|Rs\.?|₹)?\s*([0-9][0-9,]*(?:\.\d{1,2})?)",
        re.IGNORECASE,
    )
    ncb_pattern = re.compile(
        r"(?:No\s+Claim\s+Bonus(?:\s*\(NCB\))?|NCB)\s*[:\-]?\s*(\d{1,2})\s*%",
        re.IGNORECASE,
    )
    fuel_pattern = re.compile(
        r"Fuel(?:\s+Type)?\s*[:\-]?\s*(PETROL\s*/\s*CNG|PETROL\s*/\s*LPG|BI[\-\s]?FUEL|CNG|LPG|ELECTRIC|EV|DIESEL|PETROL|HYBRID)",
        re.IGNORECASE,
    )
    owner_pattern = re.compile(
        r"(?:Registered\s+Owner|Owner(?:'s)?\s+Name|Insured\s+Name)\s*[:\-]?\s*([A-Za-z][A-Za-z.\s]{2,60})",
        re.IGNORECASE,
    )
    transfer_date_pattern = re.compile(
        r"(?:Transfer\s+Date|Date\s+of\s+(?:Sale|Transfer))\s*[:\-]?\s*(\d{4}-\d{2}-\d{2}|\d{2}[/\-]\d{2}[/\-]\d{4})",
        re.IGNORECASE,
    )
    claim_date_pattern = re.compile(
        r"(?:Claim\s+Date|Date\s+of\s+Loss|Accident\s+Date)\s*[:\-]?\s*(\d{4}-\d{2}-\d{2}|\d{2}[/\-]\d{2}[/\-]\d{4})",
        re.IGNORECASE,
    )
    retrofit_pattern = re.compile(
        r"\b(CNG|LPG|BI[\-\s]?FUEL|RETROFIT)\b.*?\b(KIT|ENDORSEMENT|FITTED|CONVERSION|APPROVED)\b"
        r"|\b(RETROFIT|CNG\s+KIT|LPG\s+KIT)\b",
        re.IGNORECASE,
    )

    for entry in page_entries:
        text = entry.get("text") or ""
        if not text:
            continue

        # Registration number (validated against Indian state/UT RTO codes)
        if "registration_number" not in fields:
            for m in reg_pattern.finditer(text.upper()):
                state, dist, series, num = m.groups()
                if state in VALID_INDIAN_RTO_CODES:
                    normalized = f"{state}-{dist}-{series}-{num}"
                    _record("registration_number", normalized, entry, text.upper(), m)
                    break

        # Policy number
        if "policy_number" not in fields:
            for pat in policy_patterns:
                m = pat.search(text)
                if m:
                    _record("policy_number", m.group(1).strip().upper(), entry, text, m)
                    break

        # Chassis / VIN
        if "chassis_number" not in fields:
            m = chassis_pattern.search(text)
            if m:
                _record("chassis_number", m.group(1).strip().upper(), entry, text, m)

        # Engine number
        if "engine_number" not in fields:
            m = engine_pattern.search(text)
            if m:
                _record("engine_number", m.group(1).strip().upper(), entry, text, m)

        # IDV (INR)
        if "idv_inr" not in fields:
            m = idv_pattern.search(text)
            if m:
                raw_num = m.group(1).replace(",", "")
                try:
                    val = round(float(raw_num), 2)
                    if val >= 1000.0:
                        _record("idv_inr", val, entry, text, m)
                except ValueError:
                    pass

        # NCB %
        if "ncb_pct" not in fields:
            m = ncb_pattern.search(text)
            if m:
                val = int(m.group(1))
                if 0 <= val <= 65:
                    _record("ncb_pct", val, entry, text, m)

        # Fuel type
        if "fuel_type" not in fields:
            m = fuel_pattern.search(text)
            if m:
                _record("fuel_type", _normalize_fuel(m.group(1)), entry, text, m)

        # Owner name (stop at newline or common trailing field labels)
        if "owner_name" not in fields:
            m = owner_pattern.search(text)
            if m:
                raw_name = m.group(1).split("\n")[0]
                raw_name = re.split(
                    r"\s+(?:Policy|Registration|Vehicle|Fuel|Chassis|Engine|IDV|NCB)\b",
                    raw_name,
                    maxsplit=1,
                    flags=re.IGNORECASE,
                )[0]
                cleaned_name = re.sub(r"\s+", " ", raw_name).strip(" :-.")
                if len(cleaned_name) >= 3:
                    _record("owner_name", cleaned_name, entry, text, m)

        # Transfer date
        if "transfer_date" not in fields:
            m = transfer_date_pattern.search(text)
            if m:
                _record("transfer_date", m.group(1).strip(), entry, text, m)

        # Claim date
        if "claim_date" not in fields:
            m = claim_date_pattern.search(text)
            if m:
                _record("claim_date", m.group(1).strip(), entry, text, m)

        # CNG/LPG retrofit mention
        if "cng_lpg_retrofit_mentioned" not in fields:
            m = retrofit_pattern.search(text)
            if m:
                _record("cng_lpg_retrofit_mentioned", True, entry, text, m)

    if (
        "cng_lpg_retrofit_mentioned" not in fields
        and "fuel_type" in fields
        and any(tok in str(fields["fuel_type"]["value"]) for tok in ("CNG", "LPG", "BI-FUEL"))
    ):
        fuel_entry = fields["fuel_type"]
        fields["cng_lpg_retrofit_mentioned"] = {
            "value": True,
            "confidence": fuel_entry["confidence"],
            "page": fuel_entry["page"],
            "method": fuel_entry["method"],
            "snippet": fuel_entry["snippet"],
        }

    return fields


def cross_check_ocr_against_amendment(
    *,
    extracted_fields: dict[str, dict[str, Any]],
    overall_confidence: float | None,
    policy: Policy | None,
    version: AmendmentVersion | None,
) -> list[dict[str, Any]]:
    """Generate strictly advisory discrepancies comparing OCR fields vs policy/amendment."""
    discrepancies: list[dict[str, Any]] = []
    payload = version.payload_snapshot if version and isinstance(version.payload_snapshot, dict) else {}

    if policy is not None:
        # Registration number check
        if "registration_number" in extracted_fields:
            doc_reg = str(extracted_fields["registration_number"]["value"])
            if _normalize_alnum(doc_reg) != _normalize_alnum(policy.registration_number):
                discrepancies.append(
                    {
                        "code": "OCR_REG_NUMBER_MISMATCH",
                        "severity": "WARNING",
                        "field": "registration_number",
                        "extracted_value": doc_reg,
                        "expected_value": policy.registration_number,
                        "message": (
                            f"Advisory: Document registration number '{doc_reg}' differs from "
                            f"policy record '{policy.registration_number}'."
                        ),
                    }
                )

        # Policy number check
        if "policy_number" in extracted_fields:
            doc_pol = str(extracted_fields["policy_number"]["value"])
            if _normalize_alnum(doc_pol) != _normalize_alnum(policy.policy_number):
                discrepancies.append(
                    {
                        "code": "OCR_POLICY_NUMBER_MISMATCH",
                        "severity": "WARNING",
                        "field": "policy_number",
                        "extracted_value": doc_pol,
                        "expected_value": policy.policy_number,
                        "message": (
                            f"Advisory: Document policy number '{doc_pol}' differs from "
                            f"policy record '{policy.policy_number}'."
                        ),
                    }
                )

        # NCB % check (proposed_ncb_pct overrides policy.current_ncb_pct)
        if "ncb_pct" in extracted_fields:
            doc_ncb = int(extracted_fields["ncb_pct"]["value"])
            expected_ncb = (
                int(payload["proposed_ncb_pct"])
                if payload.get("proposed_ncb_pct") is not None
                else int(policy.current_ncb_pct)
            )
            if doc_ncb != expected_ncb:
                discrepancies.append(
                    {
                        "code": "OCR_NCB_MISMATCH",
                        "severity": "WARNING",
                        "field": "ncb_pct",
                        "extracted_value": doc_ncb,
                        "expected_value": expected_ncb,
                        "message": (
                            f"Advisory: Document NCB ({doc_ncb}%) differs from "
                            f"expected amendment/policy NCB ({expected_ncb}%)."
                        ),
                    }
                )

        # IDV deviation check (> 10%)
        if "idv_inr" in extracted_fields:
            doc_idv = float(extracted_fields["idv_inr"]["value"])
            expected_idv = (
                float(payload["proposed_idv_inr"])
                if payload.get("proposed_idv_inr") is not None
                else float(policy.current_idv_inr)
            )
            if expected_idv > 0:
                rel_diff = abs(doc_idv - expected_idv) / expected_idv
                if rel_diff > IDV_DEVIATION_THRESHOLD:
                    discrepancies.append(
                        {
                            "code": "OCR_IDV_DEVIATION",
                            "severity": "WARNING",
                            "field": "idv_inr",
                            "extracted_value": doc_idv,
                            "expected_value": expected_idv,
                            "message": (
                                f"Advisory: Document IDV (INR {doc_idv:,.0f}) deviates by "
                                f"{rel_diff * 100:.1f}% from expected IDV (INR {expected_idv:,.0f})."
                            ),
                        }
                    )

        # Fuel type mismatch check
        if "fuel_type" in extracted_fields:
            doc_fuel = _normalize_fuel(str(extracted_fields["fuel_type"]["value"]))
            pol_fuel = _normalize_fuel(policy.fuel_type)
            fuel_change_declared = bool(payload.get("fuel_or_retrofit_changed_flag"))
            if doc_fuel != pol_fuel and not (
                fuel_change_declared and any(k in doc_fuel for k in ("CNG", "LPG", "BI-FUEL"))
            ):
                discrepancies.append(
                    {
                        "code": "OCR_FUEL_MISMATCH",
                        "severity": "WARNING",
                        "field": "fuel_type",
                        "extracted_value": doc_fuel,
                        "expected_value": pol_fuel,
                        "message": (
                            f"Advisory: Document fuel type '{doc_fuel}' differs from "
                            f"policy record '{pol_fuel}'."
                        ),
                    }
                )

    if overall_confidence is not None and overall_confidence < LOW_CONFIDENCE_THRESHOLD:
        discrepancies.append(
            {
                "code": "OCR_LOW_CONFIDENCE",
                "severity": "INFO",
                "field": "overall_confidence",
                "extracted_value": round(overall_confidence, 4),
                "expected_value": LOW_CONFIDENCE_THRESHOLD,
                "message": (
                    f"Advisory: Average OCR confidence ({overall_confidence * 100:.1f}%) is below "
                    f"{LOW_CONFIDENCE_THRESHOLD * 100:.0f}%. Perform careful manual visual inspection."
                ),
            }
        )

    return discrepancies


def _next_run_number(db: Session, document_id: int) -> int:
    max_run = db.execute(
        select(func.max(DocumentOcrExtraction.run_number)).where(
            DocumentOcrExtraction.document_id == document_id
        )
    ).scalar_one_or_none()
    return int(max_run or 0) + 1


def enqueue_ocr_extraction(
    db: Session,
    *,
    doc: AmendmentDocument,
    actor: User,
) -> DocumentOcrExtraction:
    """Create a new append-only QUEUED OCR extraction run for a document."""
    extraction = DocumentOcrExtraction(
        document_id=doc.id,
        run_number=_next_run_number(db, doc.id),
        status="QUEUED",
        engine_name="pymupdf+tesseract",
        extraction_mode="PENDING",
        extracted_fields={},
        discrepancies=[],
        verification_status="UNVERIFIED",
        created_by=actor.id,
    )
    db.add(extraction)
    db.commit()
    db.refresh(extraction)
    return extraction


def _load_policy_and_version(
    db: Session, doc: AmendmentDocument
) -> tuple[AmendmentVersion | None, Policy | None]:
    version = db.get(AmendmentVersion, doc.amendment_version_id)
    if version is None:
        return None, None
    amendment = db.get(Amendment, version.amendment_id)
    if amendment is None:
        return version, None
    policy = db.get(Policy, amendment.policy_id)
    return version, policy


def _process_extraction_in_session(
    db: Session,
    extraction: DocumentOcrExtraction,
    actor: User | None,
) -> DocumentOcrExtraction:
    """Execute OCR for an extraction row safely, capturing errors without crashing."""
    doc = db.get(AmendmentDocument, extraction.document_id)
    if doc is None:
        extraction.status = "FAILED"
        extraction.extraction_mode = "FAILED"
        extraction.error_message = "Associated amendment document record not found."
        extraction.completed_at = _utcnow()
        db.commit()
        db.refresh(extraction)
        return extraction

    extraction.status = "PROCESSING"
    db.commit()

    try:
        pdf_path = resolve_pdf_path(doc)
        ocr_result = extract_pdf_text_and_ocr(pdf_path)
        extracted_fields = parse_indian_motor_fields(ocr_result["page_entries"])
        version, policy = _load_policy_and_version(db, doc)
        discrepancies = cross_check_ocr_against_amendment(
            extracted_fields=extracted_fields,
            overall_confidence=ocr_result["overall_confidence"],
            policy=policy,
            version=version,
        )

        extraction.status = "COMPLETED"
        extraction.engine_name = ocr_result["engine_name"]
        extraction.engine_version = ocr_result["engine_version"]
        extraction.extraction_mode = ocr_result["extraction_mode"]
        extraction.page_count = ocr_result["page_count"]
        extraction.pages_processed = ocr_result["pages_processed"]
        extraction.ocr_pages_count = ocr_result["ocr_pages_count"]
        extraction.overall_confidence = ocr_result["overall_confidence"]
        extraction.raw_text = ocr_result["raw_text"]
        extraction.extracted_fields = extracted_fields
        extraction.discrepancies = discrepancies
        extraction.error_message = None
        extraction.completed_at = _utcnow()

        record_audit(
            db,
            action="DOCUMENT_OCR_COMPLETED",
            entity_type="document_ocr_extraction",
            entity_id=extraction.id,
            actor=actor,
            after_state={
                "document_id": doc.id,
                "run_number": extraction.run_number,
                "extraction_mode": extraction.extraction_mode,
                "page_count": extraction.page_count,
                "ocr_pages_count": extraction.ocr_pages_count,
                "overall_confidence": extraction.overall_confidence,
                "extracted_field_keys": sorted(extracted_fields.keys()),
                "discrepancy_codes": [d["code"] for d in discrepancies],
            },
        )
    except Exception as exc:
        extraction.status = "FAILED"
        extraction.extraction_mode = "FAILED"
        extraction.error_message = str(exc)[:1000]
        extraction.completed_at = _utcnow()

        record_audit(
            db,
            action="DOCUMENT_OCR_FAILED",
            entity_type="document_ocr_extraction",
            entity_id=extraction.id,
            actor=actor,
            after_state={
                "document_id": doc.id,
                "run_number": extraction.run_number,
                "error_message": extraction.error_message,
            },
        )

    db.commit()
    db.refresh(extraction)
    return extraction


def execute_ocr_extraction_background(
    session_factory: sessionmaker,
    extraction_id: int,
    actor_id: int | None,
) -> None:
    """FastAPI BackgroundTasks entry point running OCR in its own DB session."""
    db = session_factory()
    try:
        extraction = db.get(DocumentOcrExtraction, extraction_id)
        if extraction is None:
            return
        actor = db.get(User, actor_id) if actor_id is not None else None
        _process_extraction_in_session(db, extraction, actor)
    finally:
        db.close()


def run_ocr_sync(
    db: Session,
    *,
    doc: AmendmentDocument,
    actor: User,
) -> DocumentOcrExtraction:
    """Create and execute a new append-only OCR extraction run synchronously."""
    extraction = enqueue_ocr_extraction(db, doc=doc, actor=actor)
    return _process_extraction_in_session(db, extraction, actor)


def verify_ocr_extraction(
    db: Session,
    *,
    doc_id: int,
    verification_status: str,
    verification_notes: str,
    actor: User,
) -> DocumentOcrExtraction:
    """Record human verification of the latest completed OCR extraction."""
    doc = db.get(AmendmentDocument, doc_id)
    if doc is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Document not found."
        )

    latest = db.execute(
        select(DocumentOcrExtraction)
        .where(DocumentOcrExtraction.document_id == doc_id)
        .order_by(DocumentOcrExtraction.run_number.desc())
    ).scalars().first()
    if latest is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No OCR extraction exists for this document.",
        )
    if latest.status != "COMPLETED":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot verify OCR extraction with status '{latest.status}'. Expected 'COMPLETED'.",
        )

    before_state = {
        "verification_status": latest.verification_status,
        "verified_by": latest.verified_by,
    }
    latest.verification_status = verification_status
    latest.verified_by = actor.id
    latest.verified_at = _utcnow()
    latest.verification_notes = verification_notes.strip()

    record_audit(
        db,
        action="DOCUMENT_OCR_VERIFIED",
        entity_type="document_ocr_extraction",
        entity_id=latest.id,
        actor=actor,
        before_state=before_state,
        after_state={
            "document_id": doc_id,
            "run_number": latest.run_number,
            "verification_status": latest.verification_status,
            "verification_notes": latest.verification_notes,
        },
    )
    db.commit()
    db.refresh(latest)
    return latest
