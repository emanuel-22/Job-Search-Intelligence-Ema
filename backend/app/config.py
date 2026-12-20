"""Application settings loaded from environment variables (12-factor).

All configuration lives here so the rest of the code never reads os.environ directly.
Secrets are typed as SecretStr so they are never printed in logs or reprs.
"""

from functools import lru_cache
from pathlib import Path
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# AI providers (ADR-0012, ADR-0017):
# - rules:     deterministic engine, default, offline, zero cost
# - assisted:  copy/paste with the user's own Claude/ChatGPT/Gemini subscription
# - ollama:    local model (optional)
# - gemini:    Gemini API free tier (external, optional)
# - anthropic: Claude API (external, pay-per-use, optional)
AIProviderName = Literal["rules", "assisted", "ollama", "gemini", "anthropic"]
EXTERNAL_PROVIDERS: frozenset[str] = frozenset({"gemini", "anthropic"})


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_env: Literal["local", "test", "ci", "production"] = "local"
    log_level: str = "INFO"
    log_format: Literal["json", "console"] = "json"

    database_url: str = "postgresql+psycopg://jsi:jsi@localhost:5432/jsi"
    private_data_dir: Path = Path("data/private")

    # Business timezone: stored data is always UTC; this is only for presentation.
    app_timezone: str = "America/Argentina/Buenos_Aires"

    # On-demand incremental search (ADR-0011)
    first_search_days: int = Field(default=7, ge=1, le=90)
    search_overlap_minutes: int = Field(default=60, ge=0, le=24 * 60)

    # AI: deterministic by default. External calls require an explicit opt-in.
    llm_provider: AIProviderName = "rules"
    allow_external_llm: bool = False
    llm_daily_max_calls: int = 50
    llm_daily_max_usd: float = 1.0
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "llama3.2:3b"
    gemini_api_key: SecretStr | None = None
    gemini_model: str = "gemini-flash-latest"
    anthropic_api_key: SecretStr | None = None
    anthropic_model: str = "claude-opus-5-5"

    cors_origins: list[str] = ["http://localhost:3000", "http://127.0.0.1:3000"]

    @field_validator("llm_provider", mode="before")
    @classmethod
    def _legacy_provider_alias(cls, value: str) -> str:
        # Iteration 0 called the offline provider "mock"; keep old .env files working.
        return "rules" if value == "mock" else value

    @field_validator("app_timezone")
    @classmethod
    def _valid_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except ZoneInfoNotFoundError as exc:
            raise ValueError(f"Unknown IANA timezone: {value}") from exc
        return value

    @property
    def external_llm_enabled(self) -> bool:
        """True only when an external provider is selected AND the user explicitly opted in."""
        return self.llm_provider in EXTERNAL_PROVIDERS and self.allow_external_llm


@lru_cache
def get_settings() -> Settings:
    return Settings()
