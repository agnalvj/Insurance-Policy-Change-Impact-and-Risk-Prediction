"""Append-only audit logging service."""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from backend.app.models.entities import AuditLog, User


def record_audit(
    db: Session,
    *,
    action: str,
    entity_type: str,
    entity_id: str | int,
    actor: User | None = None,
    before_state: dict[str, Any] | None = None,
    after_state: dict[str, Any] | None = None,
) -> AuditLog:
    """Append an immutable audit log entry inside the current transaction."""
    entry = AuditLog(
        actor_user_id=actor.id if actor else None,
        actor_role=actor.role if actor else "SYSTEM",
        action=action,
        entity_type=entity_type,
        entity_id=str(entity_id),
        before_state=before_state,
        after_state=after_state,
    )
    db.add(entry)
    db.flush()
    return entry
