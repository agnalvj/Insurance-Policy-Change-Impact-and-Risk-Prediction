"""Initial PostgreSQL-first schema creating all 13 core Agnal tables.

Revision ID: 0001_initial_schema
Revises: None
Create Date: 2026-12-30
"""

from __future__ import annotations

from alembic import op

from backend.app.core.database import Base
from backend.app.models import entities  # noqa: F401

revision = "0001_initial_schema"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    Base.metadata.create_all(bind=bind)


def downgrade() -> None:
    bind = op.get_bind()
    Base.metadata.drop_all(bind=bind)
