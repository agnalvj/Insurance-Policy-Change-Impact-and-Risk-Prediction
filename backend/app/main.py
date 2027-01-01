"""FastAPI application entry point for Insurance Policy Change Risk Prediction."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.app.api.v1 import (
    amendments,
    auth,
    documents,
    governance,
    health,
    outcomes,
    policies,
    reviews,
)
from backend.app.core.config import get_settings


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.APP_NAME,
        version="0.4.0",
        description=(
            "Indian motor-insurance (Private Cars & Two-Wheelers) policy amendment risk prediction "
            "API combining calibrated ML (XGBoost + SHAP), deterministic business rules, "
            "immutable versioning, PDF attachments with local advisory OCR (PyMuPDF + Tesseract), and audited workflows."
        ),
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    prefix = settings.API_V1_PREFIX
    app.include_router(health.router, prefix=prefix)
    app.include_router(auth.router, prefix=prefix)
    app.include_router(policies.router, prefix=prefix)
    app.include_router(amendments.router, prefix=prefix)
    app.include_router(documents.router, prefix=prefix)
    app.include_router(reviews.router, prefix=prefix)
    app.include_router(outcomes.router, prefix=prefix)
    app.include_router(governance.router, prefix=prefix)

    return app


app = create_app()
