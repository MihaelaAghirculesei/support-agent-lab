"""Retries temporary provider failures with growing waits (exponential backoff)."""

import logging
import time
from collections.abc import Callable

from llm.base import ChatResponse, LLMClient, LLMResponse, Message, ToolSpec, TransientLLMError

logger = logging.getLogger(__name__)


class RetryingClient:
    """Wraps any LLMClient: on a TransientLLMError it waits 2 s, 4 s, 8 s... and tries again.

    Permanent errors (wrong key, unknown model) are raised immediately: retrying cannot fix them.
    """

    def __init__(
        self,
        inner: LLMClient,
        max_attempts: int,
        base_delay_seconds: float,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        if max_attempts < 1:
            raise ValueError("max_attempts must be at least 1")
        self._inner = inner
        self._max_attempts = max_attempts
        self._base_delay = base_delay_seconds
        self._sleep = sleep

    def generate(self, prompt: str, system_prompt: str | None = None) -> LLMResponse:
        return self._call(lambda: self._inner.generate(prompt, system_prompt))

    def chat(
        self,
        messages: list[Message],
        tools: list[ToolSpec],
        system_prompt: str | None = None,
        require_tool_call: bool = False,
    ) -> ChatResponse:
        return self._call(
            lambda: self._inner.chat(messages, tools, system_prompt, require_tool_call)
        )

    def _call[T](self, request: Callable[[], T]) -> T:
        for attempt in range(1, self._max_attempts + 1):
            try:
                return request()
            except TransientLLMError as exc:
                if attempt == self._max_attempts:
                    raise TransientLLMError(
                        f"{exc} (gave up after {attempt} attempts, try again later)"
                    ) from exc
                delay = self._base_delay * 2 ** (attempt - 1)
                logger.warning("Attempt %d failed (%s). Retrying in %.0f s.", attempt, exc, delay)
                self._sleep(delay)
        raise AssertionError("unreachable")  # the loop always returns or raises
