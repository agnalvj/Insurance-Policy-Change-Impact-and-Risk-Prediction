"""Add append-only document_ocr_extractions table for Phase 2 local OCR.

Revision ID: 0002_add_document_ocr
Revises: 0001_initial_schema
Create Date: 2027-01-01
"""

from __future__ import annotations

from alembic import op

from backend.app.models.entities import DocumentOcrExtraction

revision = "0002_add_document_ocr"
down_revision = "0001_initial_schema"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    DocumentOcrExtraction.__table__.create(bind=bind, checkfirst=True)


def downgrade() -> None:
    bind = op.get_bind()
    DocumentOcrExtraction.__table__.drop(bind=bind, checkfirst=True)
