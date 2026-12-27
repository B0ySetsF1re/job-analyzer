"""`build_model`: the settings pick the model class and the Anthropic model name."""

from typing import Any

from pydantic_ai.models.anthropic import AnthropicModel
from pydantic_ai.models.test import TestModel

from app.agents.llm import build_model
from app.config import LLMProvider, Settings


def make_settings(**overrides: Any) -> Settings:
    """Valid settings without `.env`; kwargs win over any env vars of your shell.

    `Any`, not `object`: the values go on to `Settings(...)`, whose fields each have their
    own type, so `object` would fail type checking.
    """
    values: dict[str, Any] = {
        "database_url": "postgresql://test:test@localhost:5432/test",
        "jwt_secret": "x" * 32,
        "llm_provider": LLMProvider.FAKE,
    }
    values.update(overrides)

    return Settings(**values, _env_file=None)


def test_build_model_fake_returns_test_model() -> None:
    model = build_model(make_settings())

    assert isinstance(model, TestModel)


def test_build_model_anthropic_uses_configured_model_name() -> None:
    """Building the model makes no API call, so a dummy key is enough."""
    settings = make_settings(
        llm_provider=LLMProvider.ANTHROPIC,
        anthropic_model="claude-sonnet-5-5",
        anthropic_api_key="sk-ant-test",
    )

    model = build_model(settings)

    assert isinstance(model, AnthropicModel)
    assert model.model_name == "claude-sonnet-5-5"
