"""Single place that turns the LLM_PROVIDER setting into a concrete client."""

from collections.abc import Callable

from llm.base import LLMClient, LLMError
from llm.config import LLMSettings
from llm.gemini_client import GeminiClient
from llm.retry import RetryingClient
from llm.throttle import ThrottledClient

# Adding a provider (e.g. OpenAI, Mistral) = one new client class + one line here.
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
    # Throttle inside retry, so that retries are spaced out as well.
    throttled = ThrottledClient(client_class(settings), settings.min_seconds_between_requests)
    return RetryingClient(
        throttled,
        max_attempts=settings.max_attempts,
        base_delay_seconds=settings.retry_base_delay_seconds,
    )
