"""Health check endpoint."""

from __future__ import annotations

from fastapi import APIRouter

from backend.ml.registry.model_registry import load_registry_index

router = APIRouter(tags=["health"])


@router.get("/health")
def health_check() -> dict:
    index = load_registry_index()
    return {
        "status": "ok",
        "service": "agnal-insurance-risk-api",
        "active_model_version": index.get("active_version"),
    }
