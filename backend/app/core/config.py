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

    # MongoDB (official async PyMongo driver)
    mongodb_uri: str = Field(default="mongodb://localhost:27017")
    mongodb_db_name: str = Field(default="kagero_nex")

    # Google Gemini AI (Emergent Universal Key or GEMINI_API_KEY, server-side only)
    emergent_llm_key: str = ""
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"
    gemini_timeout_sec: int = 30
    gemini_max_retries: int = 2

    # Private document storage
    storage_provider: str = "local"  # local | azure_blob
    local_storage_path: str = "./data/private_documents"
    azure_storage_connection_string: str = ""
    azure_storage_container: str = "kagero-documents"

    # Browser automation (Playwright for Python)
    enable_playwright_automation: bool = False
    playwright_headless: bool = True
    playwright_timeout_ms: int = 30000

    # Persistent MongoDB-backed asyncio worker queue
    worker_concurrency: int = 2
    worker_poll_interval_sec: float = 2.0
    worker_lease_seconds: int = 120
    worker_heartbeat_seconds: int = 30

    # Security & limits
    max_upload_size_mb: int = 10
    max_request_body_mb: int = 12
    rate_limit_per_minute: int = 120
    discovery_request_timeout_sec: int = 20
    discovery_max_retries: int = 3

    @property
    def cors_origins(self) -> list[str]:
        return [o.strip() for o in self.allowed_origins.split(",") if o.strip()]

    @property
    def effective_gemini_key(self) -> str:
        if self.emergent_llm_key and self.emergent_llm_key != "MY_GEMINI_API_KEY":
            return self.emergent_llm_key
        if self.gemini_api_key and self.gemini_api_key != "MY_GEMINI_API_KEY":
            return self.gemini_api_key
        return ""

    def validate_startup(self) -> list[str]:
        warnings: list[str] = []
        if not self.mongodb_uri:
            warnings.append("MONGODB_URI is unset.")
        if not self.effective_gemini_key:
            warnings.append("Neither EMERGENT_LLM_KEY nor GEMINI_API_KEY is configured; AI runs in degraded mode.")
        if self.storage_provider == "azure_blob" and not self.azure_storage_connection_string:
            warnings.append("STORAGE_PROVIDER=azure_blob but AZURE_STORAGE_CONNECTION_STRING is empty; falling back to local storage.")
        return warnings


@lru_cache
def get_settings() -> Settings:
    return Settings()
