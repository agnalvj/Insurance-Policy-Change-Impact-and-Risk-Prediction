"""Application configuration loaded from environment variables / repo-root .env."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(REPO_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_ENV: str = "development"
    APP_NAME: str = "Insurance Policy Change Risk Prediction"
    APP_DEBUG: bool = True
    API_V1_PREFIX: str = "/api/v1"

    # PostgreSQL-first primary database URL
    DATABASE_URL: str = (
        "postgresql+psycopg://postgres:postgres@localhost:5432/motor_insurance_risk"
    )

    # JWT & Password Reset (override JWT_SECRET_KEY in .env for any non-local environment)
    JWT_SECRET_KEY: str = "DEV_ONLY_UNSAFE_LOCAL_SECRET_CHANGE_IN_ENV_FILE_2026"
    JWT_ALGORITHM: str = "HS256"
    JWT_ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    JWT_REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    PASSWORD_RESET_TOKEN_EXPIRE_MINUTES: int = 30

    # Demo seeded accounts (local development only)
    SEED_DEMO_USERS: bool = True
    DEMO_POLICY_ADMIN_EMAIL: str = "policy.admin@motorrisk.in"
    DEMO_POLICY_ADMIN_PASSWORD: str = "MotorAdmin@123"
    DEMO_UNDERWRITER_EMAIL: str = "underwriter@motorrisk.in"
    DEMO_UNDERWRITER_PASSWORD: str = "MotorUW@123"
    DEMO_AUDITOR_EMAIL: str = "auditor.manager@motorrisk.in"
    DEMO_AUDITOR_PASSWORD: str = "MotorAudit@123"

    # PDF document storage & optional local advisory OCR (PyMuPDF + Tesseract)
    PDF_STORAGE_DIR: str = str(REPO_ROOT / "storage" / "documents")
    MAX_PDF_SIZE_MB: int = 10
    OCR_ENABLED: bool = True
    TESSERACT_CMD: str = ""
    OCR_LANGUAGE: str = "eng"
    OCR_DPI: int = 300
    OCR_MAX_PAGES: int = 10
    OCR_TIMEOUT_SECONDS: int = 30
    OCR_MIN_NATIVE_TEXT_CHARS: int = 40

    # Observation window & initial ML threshold defaults (aligned with Milestone 2 v1.0.0)
    OUTCOME_REPORTING_LAG_DAYS: int = 90
    DEFAULT_LOW_RISK_MAX: float = 0.16
    DEFAULT_MEDIUM_RISK_MAX: float = 0.39

    # Model registry directories
    ACTIVE_MODEL_REGISTRY_DIR: str = str(REPO_ROOT / "backend" / "ml" / "registry")
    SAVED_MODELS_DIR: str = str(REPO_ROOT / "backend" / "ml" / "saved_models")

    # CORS
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    @property
    def max_pdf_size_bytes(self) -> int:
        return int(self.MAX_PDF_SIZE_MB) * 1024 * 1024

    @property
    def pdf_storage_path(self) -> Path:
        p = Path(self.PDF_STORAGE_DIR)
        if not p.is_absolute():
            p = (REPO_ROOT / p).resolve()
        return p


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
