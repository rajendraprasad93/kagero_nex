"""Application configuration loaded exclusively from environment variables."""

from functools import lru_cache
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "KAGERO NEX"
    environment: str = "development"
    log_level: str = "INFO"
    kagero_demo_mode: bool = True
    allowed_origins: str = "http://localhost:3000,http://localhost:5173"

    # Database
    database_url: str = Field(
        default="postgresql+psycopg://kagero:CHANGE_ME@localhost:5432/kagero_nex"
    )

    # Redis & Celery
    redis_url: str = "redis://localhost:6379/0"
    celery_broker_url: str = "redis://localhost:6379/0"
    celery_result_backend: str = "redis://localhost:6379/1"

    # AI (server-side only — never returned to clients)
    gemini_api_key: str = ""
    gemini_model: str = "gemini-helium"

    # Storage
    storage_provider: str = "local"  # local | azure_blob
    local_storage_path: str = "./data/private_documents"
    azure_storage_connection_string: str = ""
    azure_storage_container: str = "kagero-documents"

    # Automation
    enable_playwright_automation: bool = False
    playwright_headless: bool = True
    playwright_timeout_ms: int = 30000

    # Safety limits
    max_upload_size_mb: int = 10
    discovery_request_timeout_sec: int = 20
    discovery_max_retries: int = 3

    @property
    def cors_origins(self) -> list[str]:
        return [o.strip() for o in self.allowed_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
