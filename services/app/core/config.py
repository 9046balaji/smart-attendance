"""Application settings loaded from environment variables."""

from typing import Literal

from pydantic import field_validator, model_validator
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
    # Coarse per-IP ceiling only. Because every user behind a reverse proxy
    # shares one source address, this must stay well above what one person
    # needs; credential stuffing is stopped by the per-account lockout in
    # app.core.security (LOGIN_MAX_ATTEMPTS), not by this limit.
    RATE_LIMIT_LOGIN: str = "30/minute"
    RATE_LIMIT_API: str = "60/minute"
    RATE_LIMIT_EVENTS: str = "1000/minute"
    ENVIRONMENT: Literal["development", "staging", "production"] = "development"
    DISABLE_BUILTIN_WORKER: bool = False

    # Load the enrollment detector + recognizer during startup instead of on
    # first use. Off by default: uvicorn runs 4 worker processes and each one
    # that preloads costs ~475 MB resident (det_500m + w600k_r50 plus the ONNX
    # Runtime CPU arena), so preloading everywhere consumed the container's
    # entire 2 GiB limit for a model only photo enrollment touches.
    # Enable only on a dedicated enrollment instance with headroom to match.
    PRELOAD_ENROLLMENT_MODELS: bool = False

    # How long a loaded ML model may sit unused before app.core.model_registry
    # frees it and returns the pages to the OS. Long enough that a batch of
    # enrollments done back to back reuses one warm load; short enough that an
    # idle worker does not hold ~475 MB indefinitely. Set to 0 to disable
    # eviction and keep models resident once loaded.
    MODEL_IDLE_TTL_SECONDS: float = 600.0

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

    @model_validator(mode="after")
    def _enforce_production_hardening(self):
        """Refuse to start a production API with development-grade secrets.

        A weak or shared JWT signing key lets anyone mint tokens for any role,
        which defeats every authorisation check downstream, so this fails at
        boot rather than at request time.
        """
        if self.ENVIRONMENT != "production":
            return self

        weak_secrets = {
            "default_development_secret_key_32_bytes_long",
            "change_me",
            "secret",
        }
        if self.JWT_SECRET_KEY in weak_secrets or len(self.JWT_SECRET_KEY) < 32:
            raise ValueError(
                "JWT_SECRET_KEY must be a unique value of at least 32 characters "
                "in production. Generate one with: python -c "
                "\"import secrets; print(secrets.token_urlsafe(48))\""
            )

        if "*" in self.CORS_ORIGINS:
            raise ValueError(
                "CORS_ORIGINS must not contain '*' in production; list the "
                "exact frontend origins instead."
            )
        return self


settings = Settings()
