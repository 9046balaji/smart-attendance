"""Application settings loaded from environment variables."""

from typing import Literal

from pydantic import field_validator
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # Required — app will NOT start without DATABASE_URL set in environment.
    # Intentionally no default to prevent silent deployment with insecure credentials.
    # Set via DATABASE_URL env var or .env file (see .env.example).
    database_url: str
    DB_POOL_SIZE: int = 10
    DB_POOL_MAX_OVERFLOW: int = 20
    redis_url: str = "redis://localhost:6379"
    redis_stream: str = "attendance_stream"
    redis_consumer_group: str = "api_consumers"
    redis_consumer_name: str = "api-1"

    # ── Auth & Security (Doc 10) ─────────────────────────────────────────
    JWT_SECRET_KEY: str  # MUST be set via env var — no default
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    CORS_ORIGINS: list[str] = [
        "http://localhost:5173",
        "http://localhost:3000",
        "http://localhost:8501",
        "http://127.0.0.1:5173",
        "http://127.0.0.1:3000",
        "*",
    ]
    RATE_LIMIT_LOGIN: str = "60/minute"
    RATE_LIMIT_API: str = "60/minute"
    RATE_LIMIT_EVENTS: str = "1000/minute"
    ENVIRONMENT: Literal["development", "staging", "production"] = "development"
    DISABLE_BUILTIN_WORKER: bool = False

    # ── Feature Flags ──────────────────────────────────────────────────────────
    ENABLE_CODEFORMER: bool = False
    ENABLE_INSTANTID: bool = False

    # ── Upstream Services ──────────────────────────────────────────────────────
    COMPLIANCE_AGENT_URL: str = "http://localhost:8001"

    model_config = {"env_file": ".env", "extra": "ignore"}

    @field_validator("database_url", mode="before")
    @classmethod
    def _fix_db_url(cls, v: str) -> str:
        if isinstance(v, str):
            if v.endswith("?sslmode=disable"):
                v = v[: -len("?sslmode=disable")]
            if v.startswith("postgresql://"):
                v = v.replace("postgresql://", "postgresql+asyncpg://", 1)
        return v


settings = Settings()
