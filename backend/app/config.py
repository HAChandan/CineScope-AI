"""Typed application settings, loaded from environment variables and `backend/.env`.

Every variable from BACKEND_PLAN.md Section 7 is a field here. Field names are the lowercase
form of the env var names (pydantic-settings matches them case-insensitively).
"""

from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[1]
ENV_FILE = BACKEND_DIR / ".env"

LLMProvider = Literal["google_genai", "anthropic", "openai", "azure_openai"]
SearchProvider = Literal["tavily", "duckduckgo"]


class Settings(BaseSettings):
    """All configuration for the backend. Secrets are `SecretStr` so they never print."""

    model_config = SettingsConfigDict(
        env_file=ENV_FILE,
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # ---- LLM ----
    llm_provider: LLMProvider = "google_genai"
    llm_model: str = "gemini-3.5-flash-lite"
    llm_temperature: float = 0.0
    # Retries with backoff, for 429 / 503 errors that free tiers return often.
    llm_max_retries: int = Field(default=6, ge=0)
    llm_timeout_s: float = Field(default=60.0, gt=0)  # per-request timeout
    google_api_key: SecretStr | None = None
    anthropic_api_key: SecretStr | None = None
    openai_api_key: SecretStr | None = None
    azure_openai_api_key: SecretStr | None = None
    azure_openai_endpoint: str | None = None
    azure_openai_api_version: str | None = None
    azure_openai_deployment: str | None = None

    # ---- Web search ----
    tavily_api_key: SecretStr | None = None
    search_provider: SearchProvider = "tavily"

    # ---- Databases ----
    dvd_db_url: str = "postgresql://cinescope_ro:change_me@localhost:5432/dvdrental"
    app_db_url: str = "postgresql://cinescope_app_user:change_me@localhost:5432/cinescope_app"

    # ---- Agent limits ----
    max_sql_retries: int = Field(default=3, ge=0)
    max_supervisor_steps: int = Field(default=8, ge=1)
    max_revisions: int = Field(default=2, ge=0)
    sql_row_limit: int = Field(default=200, ge=1)
    llm_row_limit: int = Field(default=50, ge=1)
    sql_timeout_ms: int = Field(default=10_000, ge=1)
    require_plan_approval_default: bool = False

    # ---- API ----
    # NoDecode: read the raw string and split it ourselves instead of expecting JSON.
    cors_origins: Annotated[list[str], NoDecode] = ["http://localhost:5173"]
    log_level: str = "INFO"

    # ---- LangSmith (optional) ----
    langsmith_tracing: bool = False
    langsmith_api_key: SecretStr | None = None
    langsmith_project: str = "cinescope-ai"

    @field_validator(
        "google_api_key",
        "anthropic_api_key",
        "openai_api_key",
        "azure_openai_api_key",
        "tavily_api_key",
        "langsmith_api_key",
        "azure_openai_endpoint",
        "azure_openai_api_version",
        "azure_openai_deployment",
        mode="before",
    )
    @classmethod
    def _empty_to_none(cls, value: object) -> object:
        """Treat `KEY=` (empty) in .env as "not set"."""
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _split_cors_origins(cls, value: object) -> object:
        """Parse `CORS_ORIGINS` as a comma-separated list."""
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value

    @field_validator("log_level", mode="before")
    @classmethod
    def _upper_log_level(cls, value: object) -> object:
        return value.strip().upper() if isinstance(value, str) else value


@lru_cache
def get_settings() -> Settings:
    """Return the settings, created once and cached for the process."""
    return Settings()
