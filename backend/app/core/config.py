"""Centralized, validated application configuration via Pydantic Settings."""

from functools import lru_cache
from typing import Annotated, Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Application
    app_name: str = "NYVANTA"
    app_env: Literal["development", "staging", "production", "test"] = "development"
    app_version: str = "0.1.0-phase1"
    debug: bool = False
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    api_v1_prefix: str = "/api/v1"

    # CORS (strict explicit origins; never "*" with allow_credentials=True)
    cors_allowed_origins: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["http://localhost:3000", "http://127.0.0.1:3000"]
    )

    # PostgreSQL 16 + pgvector
    database_url: str = Field(
        default="postgresql+asyncpg://localhost:5432/nyvanta",
        description="Async SQLAlchemy DSN using asyncpg driver.",
    )
    database_sync_url: str = Field(
        default="postgresql+psycopg://localhost:5432/nyvanta",
        description="Sync SQLAlchemy DSN used by Alembic migrations.",
    )
    db_pool_size: int = Field(default=5, ge=1, le=50)
    db_max_overflow: int = Field(default=10, ge=0, le=100)
    db_pool_timeout_seconds: int = Field(default=30, ge=1, le=120)

    # Redis 7
    redis_url: str = Field(default="redis://localhost:6379/0")
    celery_broker_url: str = Field(default="redis://localhost:6379/1")
    celery_result_backend: str = Field(default="redis://localhost:6379/2")

    # Celery task defaults
    celery_task_soft_time_limit: int = Field(default=60, ge=5, le=3600)
    celery_task_time_limit: int = Field(default=120, ge=10, le=7200)
    celery_task_default_retry_delay: int = Field(default=5, ge=1, le=300)
    celery_task_max_retries: int = Field(default=3, ge=0, le=10)

    # Health check timeouts
    readiness_check_timeout_seconds: float = Field(default=2.0, gt=0.1, le=30.0)

    @field_validator("cors_allowed_origins", mode="before")
    @classmethod
    def parse_cors_origins(cls, value: str | list[str]) -> list[str]:
        """Accept either a comma-separated string or a JSON/list of origins."""
        if isinstance(value, str):
            origins = [origin.strip() for origin in value.split(",") if origin.strip()]
        else:
            origins = [origin.strip() for origin in value if origin.strip()]

        if "*" in origins:
            raise ValueError("Wildcard '*' is forbidden in CORS_ALLOWED_ORIGINS.")
        return origins

    @field_validator("api_v1_prefix")
    @classmethod
    def normalize_prefix(cls, value: str) -> str:
        """Ensure API prefix starts with '/' and has no trailing slash."""
        stripped = value.strip().rstrip("/")
        if not stripped.startswith("/"):
            raise ValueError("API_V1_PREFIX must start with '/'.")
        return stripped


@lru_cache
def get_settings() -> Settings:
    """Return cached singleton Settings instance."""
    return Settings()
