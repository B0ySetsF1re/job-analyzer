"""Settings loading. `_env_file=None` keeps your local `.env` out of these tests;
`monkeypatch` sets/removes env vars for one test and restores them afterwards."""

import pytest
from pydantic import SecretStr, ValidationError

from app.config import LLMProvider, Settings

DB_URL = "postgresql://user:pass@localhost:5432/db"


@pytest.fixture(autouse=True)
def jwt_secret_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """`jwt_secret` is required too; set it so each test only varies what it checks."""
    monkeypatch.setenv("JWT_SECRET", "x" * 32)


def test_reads_values_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "prod")
    monkeypatch.setenv("DATABASE_URL", DB_URL)

    settings = Settings(_env_file=None)

    assert settings.app_env == "prod"
    assert str(settings.database_url) == DB_URL


def test_app_env_defaults_to_dev(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("APP_ENV", raising=False)
    monkeypatch.setenv("DATABASE_URL", DB_URL)

    assert Settings(_env_file=None).app_env == "dev"


def test_missing_database_url_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    """`database_url` has no default: a missing value fails at load time, not on first use."""
    monkeypatch.delenv("DATABASE_URL", raising=False)

    with pytest.raises(ValidationError, match="database_url"):
        Settings(_env_file=None)


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("APP_ENV", "staging"),  # not in the Literal
        ("DATABASE_URL", "mysql://user:pass@localhost/db"),  # wrong scheme
        ("JWT_SECRET", "too-short"),  # under 32 chars
        ("LLM_PROVIDER", "openai"),  # not an LLMProvider member
    ],
)
def test_rejects_invalid_values(monkeypatch: pytest.MonkeyPatch, name: str, value: str) -> None:
    monkeypatch.setenv("DATABASE_URL", DB_URL)
    monkeypatch.setenv(name, value)

    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_llm_provider_defaults_to_fake(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", DB_URL)
    monkeypatch.delenv("LLM_PROVIDER", raising=False)

    settings = Settings(_env_file=None)

    assert settings.llm_provider is LLMProvider.FAKE
    assert settings.anthropic_model == "claude-haiku-5-5"


def test_fake_provider_needs_no_api_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", DB_URL)
    monkeypatch.setenv("LLM_PROVIDER", "fake")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)

    settings = Settings(_env_file=None)

    assert settings.llm_provider is LLMProvider.FAKE
    assert settings.anthropic_api_key is None


def test_anthropic_without_api_key_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", DB_URL)
    monkeypatch.setenv("LLM_PROVIDER", "anthropic")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)

    with pytest.raises(ValidationError, match="anthropic_api_key"):
        Settings(_env_file=None)


def test_anthropic_with_empty_api_key_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    """Regression guard: the empty `ANTHROPIC_API_KEY=` from `.env.example` is not a key."""
    monkeypatch.setenv("DATABASE_URL", DB_URL)
    monkeypatch.setenv("LLM_PROVIDER", "anthropic")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "")

    with pytest.raises(ValidationError, match="anthropic_api_key"):
        Settings(_env_file=None)


def test_anthropic_settings_read_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", DB_URL)
    monkeypatch.setenv("LLM_PROVIDER", "anthropic")
    monkeypatch.setenv("ANTHROPIC_MODEL", "claude-sonnet-5-5")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test")

    settings = Settings(_env_file=None)

    assert settings.llm_provider is LLMProvider.ANTHROPIC
    assert settings.anthropic_model == "claude-sonnet-5-5"
    assert isinstance(settings.anthropic_api_key, SecretStr)
    assert settings.anthropic_api_key.get_secret_value() == "sk-ant-test"
    assert "sk-ant-test" not in repr(settings)
