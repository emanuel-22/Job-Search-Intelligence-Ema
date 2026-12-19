"""Application settings loaded from environment variables (12-factor).

All configuration lives here so the rest of the code never reads os.environ directly.
Secrets are typed as SecretStr so they are never printed in logs or reprs.
"""

from functools import lru_cache
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_env: Literal["local", "test", "ci", "production"] = "local"
    log_level: str = "INFO"
    log_format: Literal["json", "console"] = "json"

    database_url: str = "postgresql+psycopg://jsi:jsi@localhost:5432/jsi"

    # Business timezone: stored data is always UTC, this is only for scheduling/presentation.
    app_timezone: str = "America/Argentina/Buenos_Aires"
    daily_run_time: str = Field(default="07:30", pattern=r"^\d{2}:\d{2}$")

    # LLM: offline mock by default. External calls require an explicit opt-in.
    llm_provider: Literal["mock", "anthropic"] = "mock"
    allow_external_llm: bool = False
    anthropic_api_key: SecretStr | None = None
    anthropic_model: str = "claude-opus-5-5"
    llm_daily_max_calls: int = 50
    llm_daily_max_usd: float = 1.0

    cors_origins: list[str] = ["http://localhost:3000", "http://127.0.0.1:3000"]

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
        """True only when a real provider is selected AND the user explicitly opted in."""
        return self.llm_provider != "mock" and self.allow_external_llm


@lru_cache
def get_settings() -> Settings:
    return Settings()
