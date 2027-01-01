"""PDF upload and secure authenticated download service.

Phase 2 adds optional local advisory OCR (`backend.app.services.ocr_service`) using
PyMuPDF + Tesseract. OCR never alters submitted amendment payloads, mandatory rule
results, or ML risk predictions.
"""

from __future__ import annotations

import hashlib
import uuid
from pathlib import Path

from fastapi import HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from backend.app.core.config import get_settings
from backend.app.models.entities import AmendmentDocument, AmendmentVersion, User
from backend.app.services.audit_service import record_audit

PDF_MAGIC_BYTES = b"%PDF-"


def _sanitize_original_filename(filename: str) -> str:
    return Path(filename).name.replace("\x00", "")[:240] or "document.pdf"


async def save_amendment_pdf(
    db: Session,
    *,
    version: AmendmentVersion,
    upload: UploadFile,
    document_type: str,
    actor: User,
) -> AmendmentDocument:
    """Validate and store a PDF linked to an exact AmendmentVersion."""
    settings = get_settings()
    orig_name = _sanitize_original_filename(upload.filename or "document.pdf")

    if not orig_name.lower().endswith(".pdf"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only .pdf files are accepted for supporting documentation.",
        )
    if (upload.content_type or "").lower() not in ("application/pdf", "application/x-pdf"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid MIME type '{upload.content_type}'. Expected application/pdf.",
        )

    content = await upload.read()
    if len(content) == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded PDF file is empty.",
        )
    if len(content) > settings.max_pdf_size_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=f"PDF exceeds maximum allowed size of {settings.MAX_PDF_SIZE_MB} MB.",
        )
    if not content.startswith(PDF_MAGIC_BYTES):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="File content does not match a valid PDF header (%PDF-).",
        )

    storage_dir = settings.pdf_storage_path
    storage_dir.mkdir(parents=True, exist_ok=True)
    stored_name = f"{uuid.uuid4().hex}.pdf"
    dest_path = (storage_dir / stored_name).resolve()
    if storage_dir.resolve() not in dest_path.parents:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid storage path.")

    dest_path.write_bytes(content)
    checksum = hashlib.sha256(content).hexdigest()

    doc = AmendmentDocument(
        amendment_version_id=version.id,
        original_filename=orig_name,
        stored_filename=stored_name,
        content_type="application/pdf",
        file_size_bytes=len(content),
        sha256_checksum=checksum,
        document_type=document_type[:64] or "SUPPORTING_PDF",
        uploaded_by=actor.id,
    )
    db.add(doc)
    db.flush()

    record_audit(
        db,
        action="DOCUMENT_UPLOADED",
        entity_type="amendment_document",
        entity_id=doc.id,
        actor=actor,
        after_state={
            "amendment_version_id": version.id,
            "original_filename": orig_name,
            "file_size_bytes": len(content),
            "sha256_checksum": checksum,
        },
    )
    db.commit()
    db.refresh(doc)
    return doc


def resolve_pdf_path(doc: AmendmentDocument) -> Path:
    """Resolve stored PDF path safely guarding against path traversal."""
    settings = get_settings()
    storage_dir = settings.pdf_storage_path.resolve()
    target = (storage_dir / Path(doc.stored_filename).name).resolve()
    if storage_dir not in target.parents or not target.exists():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Stored PDF document not found on server.",
        )
    return target
