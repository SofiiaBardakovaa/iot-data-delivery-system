"""Application settings loaded from environment variables."""

from functools import lru_cache
from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


DEV_JWT_SECRET = "dev-only-insecure-secret-key-change-in-prod-32bytes"
_PLACEHOLDER_SECRET_PREFIXES = ("dev-only", "replace-with", "changeme")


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
    log_level: str = Field(default="INFO", alias="LOG_LEVEL", pattern="^(DEBUG|INFO|WARNING|ERROR)$")
    log_json: bool = Field(default=False, alias="LOG_JSON")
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

    jwt_secret_key: str = Field(
        default=DEV_JWT_SECRET,
        alias="JWT_SECRET_KEY",
        min_length=16,
    )
    jwt_algorithm: str = Field(default="HS256", alias="JWT_ALGORITHM")
    jwt_access_token_expire_minutes: int = Field(
        default=60,
        alias="JWT_ACCESS_TOKEN_EXPIRE_MINUTES",
        ge=5,
        le=1440,
    )
    strict_auth_mode: bool = Field(default=False, alias="STRICT_AUTH_MODE")

    llm_provider_url: str | None = Field(default=None, alias="LLM_PROVIDER_URL")
    # OpenAI-compatible Chat Completions endpoint. Supports hosted providers and local Ollama.
    llm_model_name: str | None = Field(default=None, alias="LLM_MODEL_NAME")
    llm_api_key: str | None = Field(default=None, alias="LLM_API_KEY")
    llm_timeout_seconds: float = Field(default=45.0, alias="LLM_TIMEOUT_SECONDS", ge=1.0, le=180.0)
    llm_max_events: int = Field(default=150, alias="LLM_MAX_EVENTS", ge=10, le=1000)
    llm_max_attempts: int = Field(default=200, alias="LLM_MAX_ATTEMPTS", ge=10, le=2000)

    @property
    def is_production(self) -> bool:
        """Return True for the containerized deployment profile."""
        return self.app_env.strip().lower() == "production"

    @model_validator(mode="after")
    def refuse_insecure_production_secret(self) -> "Settings":
        """Fail fast instead of signing production tokens with a publicly known key."""
        secret = self.jwt_secret_key
        if self.is_production and (
            len(secret) < 32 or secret.lower().startswith(_PLACEHOLDER_SECRET_PREFIXES)
        ):
            raise ValueError(
                "JWT_SECRET_KEY must be a unique random value of at least 32 characters when "
                "APP_ENV=production. Run: python scripts/init_env.py"
            )
        return self


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
