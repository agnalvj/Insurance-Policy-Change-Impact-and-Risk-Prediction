"""PDF document upload, metadata listing, local advisory OCR & authenticated download endpoints."""

from __future__ import annotations

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    Form,
    HTTPException,
    UploadFile,
    status,
)
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload, sessionmaker

from backend.app.core.config import get_settings
from backend.app.core.database import get_db
from backend.app.core.deps import get_current_user, require_roles
from backend.app.models.entities import (
    ROLE_AUDITOR_MANAGER,
    ROLE_POLICY_ADMIN,
    ROLE_UNDERWRITER,
    AmendmentDocument,
    AmendmentVersion,
    DocumentOcrExtraction,
    User,
)
from backend.app.schemas.governance import (
    DocumentOcrRead,
    DocumentOcrVerifyRequest,
    DocumentRead,
)
from backend.app.services.document_service import resolve_pdf_path, save_amendment_pdf
from backend.app.services.ocr_service import (
    enqueue_ocr_extraction,
    execute_ocr_extraction_background,
    run_ocr_sync,
    verify_ocr_extraction,
)

router = APIRouter(tags=["documents"])


@router.post(
    "/amendments/{amendment_id}/versions/{version_number}/documents",
    response_model=DocumentRead,
    status_code=status.HTTP_201_CREATED,
)
async def upload_document(
    amendment_id: int,
    version_number: int,
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    document_type: str = Form("SUPPORTING_PDF"),
    run_ocr: bool = Form(True),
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
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Amendment version not found."
        )
    doc = await save_amendment_pdf(
        db, version=ver, upload=file, document_type=document_type, actor=actor
    )
    if get_settings().OCR_ENABLED and run_ocr:
        ext = enqueue_ocr_extraction(db, doc=doc, actor=actor)
        session_factory = sessionmaker(
            autocommit=False, autoflush=False, bind=db.get_bind(), future=True
        )
        background_tasks.add_task(
            execute_ocr_extraction_background, session_factory, ext.id, actor.id
        )
    return db.execute(
        select(AmendmentDocument)
        .options(selectinload(AmendmentDocument.ocr_extractions))
        .where(AmendmentDocument.id == doc.id)
    ).scalar_one()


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
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Amendment version not found."
        )
    return list(
        db.execute(
            select(AmendmentDocument)
            .options(selectinload(AmendmentDocument.ocr_extractions))
            .where(AmendmentDocument.amendment_version_id == ver.id)
            .order_by(AmendmentDocument.uploaded_at.desc())
        )
        .scalars()
        .all()
    )


@router.get("/documents/{doc_id}/download")
def download_document(
    doc_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> FileResponse:
    doc = db.get(AmendmentDocument, doc_id)
    if doc is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Document not found."
        )
    file_path = resolve_pdf_path(doc)
    return FileResponse(
        path=str(file_path),
        media_type="application/pdf",
        filename=doc.original_filename,
    )


@router.get("/documents/{doc_id}/ocr", response_model=DocumentOcrRead)
def get_latest_document_ocr(
    doc_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> DocumentOcrExtraction:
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
            detail="No OCR extraction found for this document.",
        )
    return latest


@router.get("/documents/{doc_id}/ocr/history", response_model=list[DocumentOcrRead])
def list_document_ocr_history(
    doc_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> list[DocumentOcrExtraction]:
    doc = db.get(AmendmentDocument, doc_id)
    if doc is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Document not found."
        )
    return list(
        db.execute(
            select(DocumentOcrExtraction)
            .where(DocumentOcrExtraction.document_id == doc_id)
            .order_by(DocumentOcrExtraction.run_number.desc())
        )
        .scalars()
        .all()
    )


@router.post(
    "/documents/{doc_id}/ocr/run",
    response_model=DocumentOcrRead,
    status_code=status.HTTP_201_CREATED,
)
def rerun_document_ocr(
    doc_id: int,
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles(ROLE_POLICY_ADMIN, ROLE_UNDERWRITER)),
) -> DocumentOcrExtraction:
    doc = db.get(AmendmentDocument, doc_id)
    if doc is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Document not found."
        )
    return run_ocr_sync(db, doc=doc, actor=actor)


@router.post("/documents/{doc_id}/ocr/verify", response_model=DocumentOcrRead)
def verify_document_ocr(
    doc_id: int,
    body: DocumentOcrVerifyRequest,
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles(ROLE_UNDERWRITER, ROLE_AUDITOR_MANAGER)),
) -> DocumentOcrExtraction:
    return verify_ocr_extraction(
        db,
        doc_id=doc_id,
        verification_status=body.verification_status,
        verification_notes=body.verification_notes,
        actor=actor,
    )
