"""Application settings, loaded from environment variables and the repo-root `.env`."""

from enum import StrEnum
from functools import lru_cache
from pathlib import Path
from typing import Literal, Self

from pydantic import Field, PostgresDsn, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# backend/app/config.py → parents[2] is the repo root. Resolved from this file, not the
# working directory, so it works from anywhere. A missing file is ignored (e.g. in Docker,
# where compose passes real env vars instead).
ENV_FILE = Path(__file__).resolve().parents[2] / ".env"

type AppEnv = Literal["dev", "test", "prod"]


class LLMProvider(StrEnum):
    """Which LLM the agents use: `fake` (no network, no cost) or the paid Anthropic API."""

    FAKE = "fake"
    ANTHROPIC = "anthropic"


class Settings(BaseSettings):
    """Typed app configuration, validated when it's created.

    Field names map to env vars case-insensitively (`database_url` ← `DATABASE_URL`).
    Priority: constructor kwargs → env vars → repo-root `.env` → field defaults.
    """

    model_config = SettingsConfigDict(
        env_file=ENV_FILE,
        env_file_encoding="utf-8",
        extra="ignore",  # .env also holds POSTGRES_* for docker-compose
    )

    app_env: AppEnv = "dev"
    database_url: PostgresDsn  # required: no default, startup fails if missing

    # HS256 signing key for access tokens. `SecretStr` prints as `**********` in logs and
    # reprs; read it with `.get_secret_value()`. 32+ chars, so a weak key fails at startup.
    jwt_secret: SecretStr = Field(min_length=32)
    jwt_expires_minutes: int = 60 * 24  # 1 day; no refresh tokens yet

    # LLM for the agents, turned into a model by `app.agents.llm.build_model`. `fake` by
    # default, so a fresh clone and the tests run without a key and cost nothing.
    llm_provider: LLMProvider = LLMProvider.FAKE
    anthropic_model: str = "claude-haiku-5-5"
    anthropic_api_key: SecretStr | None = None  # required when llm_provider is anthropic

    # `mode="after"` runs on the finished model, so it can compare fields (≈ a zod
    # `.refine()` on the whole object). Returns `self`, the validated settings.
    @model_validator(mode="after")
    def require_key_for_anthropic(self) -> Self:
        """Fail at startup, not on the first LLM call, when the Anthropic key is missing.

        Empty counts as missing: `ANTHROPIC_API_KEY=` in `.env` loads as `SecretStr("")`,
        not `None`.
        """
        key = self.anthropic_api_key
        is_missing = key is None or not key.get_secret_value()

        if self.llm_provider is LLMProvider.ANTHROPIC and is_missing:
            raise ValueError("anthropic_api_key is required when llm_provider is 'anthropic'")

        return self


@lru_cache
def get_settings() -> Settings:
    """Settings singleton. Inject with `Depends(get_settings)`; override in tests via
    `app.dependency_overrides[get_settings]`."""
    return Settings()  # required fields come from env
