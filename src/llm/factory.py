"""Single place that turns the LLM_PROVIDER setting into a concrete client."""

from collections.abc import Callable

from llm.base import LLMClient, LLMError
from llm.config import LLMSettings
from llm.gemini_client import GeminiClient

# Adding a provider (e.g. Claude, OpenAI) = one new client class + one line here.
_PROVIDERS: dict[str, Callable[[LLMSettings], LLMClient]] = {
    "gemini": GeminiClient,
}


def create_client(settings: LLMSettings) -> LLMClient:
    try:
        client_class = _PROVIDERS[settings.provider]
    except KeyError:
        supported = ", ".join(sorted(_PROVIDERS))
        raise LLMError(
            f"Unknown LLM_PROVIDER '{settings.provider}'. Supported: {supported}."
        ) from None
    return client_class(settings)
