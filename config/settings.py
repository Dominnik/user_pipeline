"""Application settings loaded from environment variables and .env."""

from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration for the service."""

    app_name: str = Field(default="Minimal LLM Service", validation_alias="APP_NAME")
    app_host: str = Field(default="127.0.0.1", validation_alias="APP_HOST")
    app_port: int = Field(default=8000, validation_alias="APP_PORT")

    llm_base_url: str | None = Field(default=None, validation_alias="LLM_BASE_URL")
    llm_api_key: SecretStr | None = Field(default=None, validation_alias="LLM_API_KEY")
    llm_model: str | None = Field(default=None, validation_alias="LLM_MODEL")
    llm_temperature: float = Field(default=0.2, validation_alias="LLM_TEMPERATURE")
    llm_timeout_seconds: float = Field(default=10, validation_alias="LLM_TIMEOUT_SECONDS")
    llm_max_attempts: int = Field(default=3, validation_alias="LLM_MAX_ATTEMPTS")
    llm_backoff_base_seconds: float = Field(
        default=0.5,
        validation_alias="LLM_BACKOFF_BASE_SECONDS",
    )

    cache_ttl_seconds: int = Field(default=600, validation_alias="CACHE_TTL_SECONDS")
    max_message_length: int = Field(default=1000, validation_alias="MAX_MESSAGE_LENGTH")
    prompt_version: str = Field(default="v1", validation_alias="PROMPT_VERSION")

    log_level: str = Field(default="INFO", validation_alias="LOG_LEVEL")
    log_file: str = Field(default="logs/service.log", validation_alias="LOG_FILE")
    log_payload_max_length: int = Field(
        default=500,
        validation_alias="LOG_PAYLOAD_MAX_LENGTH",
    )

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        populate_by_name=True,
    )

    @property
    def log_file_path(self) -> Path:
        """Return the configured log file as a Path."""
        return Path(self.log_file)


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings."""
    return Settings()
