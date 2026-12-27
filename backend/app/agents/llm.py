"""Builds the LLM the agents run on, from settings.

PydanticAI's abstract `Model` is the shared interface (the Strategy): `TestModel` and
`AnthropicModel` both implement it, and an agent runs the same way with either one. This
module is the only place that imports the concrete classes. Everything else takes a
`Model` (≈ a NestJS `useFactory` provider that picks the implementation from config).
"""

from pydantic_ai.models import Model
from pydantic_ai.models.anthropic import AnthropicModel
from pydantic_ai.models.test import TestModel
from pydantic_ai.providers.anthropic import AnthropicProvider

from app.config import LLMProvider, Settings


def build_model(settings: Settings) -> Model:
    """The model selected by `settings.llm_provider`.

    `fake` gives a `TestModel`: no network, no cost, and schema-valid dummy output that is
    the same on every run. `anthropic` calls the paid API with `settings.anthropic_model`.
    Building a model makes no network call; requests happen when an agent runs.
    """
    match settings.llm_provider:
        case LLMProvider.FAKE:
            return TestModel()
        case LLMProvider.ANTHROPIC:
            # Passed explicitly, so the key comes from our settings, not from whatever
            # `ANTHROPIC_API_KEY` the process env has. The provider takes the `SecretStr`
            # as it is.
            provider = AnthropicProvider(api_key=settings.anthropic_api_key)

            return AnthropicModel(settings.anthropic_model, provider=provider)
