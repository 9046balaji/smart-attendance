"""Application settings loaded from environment variables."""

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    database_url: str = (
        "postgresql+asyncpg://sc_user:sc_password_change_in_prod"
        "@localhost:5432/smartclass"
    )
    redis_url: str = "redis://localhost:6379"
    redis_stream: str = "attendance_stream"
    redis_consumer_group: str = "api_consumers"
    redis_consumer_name: str = "api-1"

    model_config = {"env_file": ".env", "extra": "ignore"}


settings = Settings()
