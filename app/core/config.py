"""Application settings loaded from environment variables."""

from functools import lru_cache
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration for the IoT Data Delivery Control System API."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = Field(
        default="IoT Data Delivery Control System API",
        alias="APP_NAME",
    )
    app_version: str = Field(default="1.0.0", alias="APP_VERSION")
    app_env: str = Field(default="development", alias="APP_ENV")
    debug: bool = Field(default=False, alias="DEBUG")
    api_v1_prefix: str = Field(default="/api/v1", alias="API_V1_PREFIX")

    database_url: str = Field(
        default="postgresql+psycopg://iot_user:iot_password@localhost:5432/iot_delivery_db",
        alias="DATABASE_URL",
    )
    cors_origins: list[str] = Field(default=["*"], alias="CORS_ORIGINS")

    default_retry_base_delay_seconds: float = Field(
        default=2.0,
        alias="DEFAULT_RETRY_BASE_DELAY_SECONDS",
        ge=0.1,
    )
    default_retry_max_delay_seconds: float = Field(
        default=60.0,
        alias="DEFAULT_RETRY_MAX_DELAY_SECONDS",
        ge=1.0,
    )


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
