"""Idempotent seeder for demo accounts, default risk thresholds, and ML registry sync."""

from __future__ import annotations

import json
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.core.config import get_settings
from backend.app.core.database import SessionLocal
from backend.app.core.security import hash_password
from backend.app.models.entities import (
    ROLE_AUDITOR_MANAGER,
    ROLE_POLICY_ADMIN,
    ROLE_UNDERWRITER,
    ModelRegistryRecord,
    RiskThresholdConfig,
    User,
)
from backend.ml.registry.model_registry import REGISTRY_DIR, load_registry_index


def seed_database(db: Session) -> dict[str, int]:
    """Seed 3 demo role accounts, initial active threshold config, and ML registry entries."""
    settings = get_settings()
    created_users = 0

    demo_specs = [
        (settings.DEMO_POLICY_ADMIN_EMAIL, "Priya Nair (Policy Admin)", ROLE_POLICY_ADMIN, settings.DEMO_POLICY_ADMIN_PASSWORD),
        (settings.DEMO_UNDERWRITER_EMAIL, "Rohan Kulkarni (Underwriter)", ROLE_UNDERWRITER, settings.DEMO_UNDERWRITER_PASSWORD),
        (settings.DEMO_AUDITOR_EMAIL, "Meera Iyer (Auditor / Manager)", ROLE_AUDITOR_MANAGER, settings.DEMO_AUDITOR_PASSWORD),
    ]
    for email, full_name, role, raw_pw in demo_specs:
        exists = db.execute(select(User).where(User.email == email.lower())).scalar_one_or_none()
        if exists is None:
            db.add(
                User(
                    email=email.lower(),
                    full_name=full_name,
                    role=role,
                    password_hash=hash_password(raw_pw),
                    is_active=True,
                )
            )
            created_users += 1

    db.flush()

    created_thresholds = 0
    active_thresh = db.execute(
        select(RiskThresholdConfig).where(RiskThresholdConfig.is_active.is_(True))
    ).scalar_one_or_none()
    if active_thresh is None:
        db.add(
            RiskThresholdConfig(
                low_max=settings.DEFAULT_LOW_RISK_MAX,
                medium_max=settings.DEFAULT_MEDIUM_RISK_MAX,
                reason="Initial validation-tuned defaults from Milestone 2 XGBoost v1.0.0.",
                is_active=True,
                updated_by=None,
            )
        )
        created_thresholds = 1

    synced_models = sync_model_registry_to_db(db)
    db.commit()
    return {
        "created_users": created_users,
        "created_thresholds": created_thresholds,
        "synced_models": synced_models,
    }


def sync_model_registry_to_db(db: Session) -> int:
    """Mirror entries from backend/ml/registry/registry_index.json into model_registry table."""
    index = load_registry_index()
    synced = 0
    for version, entry in index.get("models", {}).items():
        meta_path = REGISTRY_DIR / Path(entry["metadata_path"]).name
        metrics: dict = {}
        if meta_path.exists():
            with meta_path.open(encoding="utf-8") as f:
                full_meta = json.load(f)
                metrics = full_meta.get("metrics", {})

        existing = db.execute(
            select(ModelRegistryRecord).where(ModelRegistryRecord.model_version == version)
        ).scalar_one_or_none()
        if existing is None:
            db.add(
                ModelRegistryRecord(
                    model_version=version,
                    algorithm=entry["algorithm"],
                    artifact_path=entry["artifact_path"],
                    artifact_sha256=entry["artifact_sha256"],
                    status=entry["status"],
                    metrics=metrics,
                    default_thresholds=entry.get("default_thresholds", {"low_max": 0.16, "medium_max": 0.39}),
                )
            )
            synced += 1
        else:
            existing.status = entry["status"]
            existing.metrics = metrics
            existing.artifact_sha256 = entry["artifact_sha256"]
    return synced


def main() -> None:
    db = SessionLocal()
    try:
        result = seed_database(db)
        print("Seed completed:", result)
    finally:
        db.close()


if __name__ == "__main__":
    main()
