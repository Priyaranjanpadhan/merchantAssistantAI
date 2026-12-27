from collections.abc import Callable
from typing import Any, Protocol

from langchain.chat_models import init_chat_model

from app.config import settings


class LLMClient(Protocol):
    """Contract (interface) that any real or fake LLM must satisfy.

    Any object with an `.invoke(prompt: str)` method automatically matches
    this protocol—whether it is Google Gemini, OpenAI, or our test FakeLLM.
    """

    def invoke(self, prompt: str, config: dict[str, Any] | None = None) -> Any: ...


def build_gemini_llm() -> LLMClient:
    """Build the real production Gemini LLM with automatic backup fallback."""
    api_key = settings.require_gemini_api_key()
    primary_model = init_chat_model(
        settings.primary_model,
        api_key=api_key,
        timeout=settings.llm_timeout,
        max_retries=settings.llm_max_retries,
    )
    backup_model = init_chat_model(
        settings.backup_model,
        api_key=api_key,
        timeout=settings.llm_timeout,
        max_retries=settings.llm_max_retries,
    )
    return primary_model.with_fallbacks([backup_model])


# Module-level pointer to whichever factory builds the default LLM.
# In production, this ALWAYS points to build_gemini_llm.
# In tests or CI harnesses, external test code can swap this via set_llm_factory().
_llm_factory: Callable[[], LLMClient] = build_gemini_llm


def get_default_llm() -> LLMClient:
    """Return an LLM instance created by the currently registered factory."""
    return _llm_factory()


def set_llm_factory(factory: Callable[[], LLMClient]) -> None:
    """Override the default LLM factory (intended for test/CI harnesses only)."""
    global _llm_factory
    _llm_factory = factory


def reset_llm_factory() -> None:
    """Restore the default LLM factory back to production Gemini."""
    global _llm_factory
    _llm_factory = build_gemini_llm