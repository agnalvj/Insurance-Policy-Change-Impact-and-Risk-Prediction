"""PDF document upload, metadata listing, and authenticated manual download endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.core.database import get_db
from backend.app.core.deps import get_current_user, require_roles
from backend.app.models.entities import (
    ROLE_POLICY_ADMIN,
    AmendmentDocument,
    AmendmentVersion,
    User,
)
from backend.app.schemas.governance import DocumentRead
from backend.app.services.document_service import resolve_pdf_path, save_amendment_pdf

router = APIRouter(tags=["documents"])


@router.post(
    "/amendments/{amendment_id}/versions/{version_number}/documents",
    response_model=DocumentRead,
    status_code=status.HTTP_201_CREATED,
)
async def upload_document(
    amendment_id: int,
    version_number: int,
    file: UploadFile = File(...),
    document_type: str = Form("SUPPORTING_PDF"),
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles(ROLE_POLICY_ADMIN)),
) -> AmendmentDocument:
    ver = db.execute(
        select(AmendmentVersion).where(
            AmendmentVersion.amendment_id == amendment_id,
            AmendmentVersion.version_number == version_number,
        )
    ).scalar_one_or_none()
    if ver is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Amendment version not found.")
    return await save_amendment_pdf(
        db, version=ver, upload=file, document_type=document_type, actor=actor
    )


@router.get(
    "/amendments/{amendment_id}/versions/{version_number}/documents",
    response_model=list[DocumentRead],
)
def list_version_documents(
    amendment_id: int,
    version_number: int,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> list[AmendmentDocument]:
    ver = db.execute(
        select(AmendmentVersion).where(
            AmendmentVersion.amendment_id == amendment_id,
            AmendmentVersion.version_number == version_number,
        )
    ).scalar_one_or_none()
    if ver is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Amendment version not found.")
    return list(
        db.execute(
            select(AmendmentDocument)
            .where(AmendmentDocument.amendment_version_id == ver.id)
            .order_by(AmendmentDocument.uploaded_at.desc())
        ).scalars().all()
    )


@router.get("/documents/{doc_id}/download")
def download_document(
    doc_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> FileResponse:
    doc = db.get(AmendmentDocument, doc_id)
    if doc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")
    file_path = resolve_pdf_path(doc)
    return FileResponse(
        path=str(file_path),
        media_type="application/pdf",
        filename=doc.original_filename,
    )
