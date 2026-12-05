"""Retries temporary provider failures with growing waits (exponential backoff)."""

import logging
import time
from collections.abc import Callable
from dataclasses import dataclass, field

from llm.base import ChatResponse, LLMClient, LLMResponse, Message, ToolSpec, TransientLLMError

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class RetryPolicy:
    """On a TransientLLMError: wait 2 s, 4 s, 8 s... and try again, up to max_attempts in total.

    Permanent errors (wrong key, unknown model) are raised immediately: retrying cannot fix them.
    """

    max_attempts: int
    base_delay_seconds: float
    sleep: Callable[[float], None] = field(default=time.sleep, compare=False)

    def __post_init__(self) -> None:
        if self.max_attempts < 1:
            raise ValueError("max_attempts must be at least 1")

    def call[T](self, request: Callable[[], T]) -> T:
        for attempt in range(1, self.max_attempts + 1):
            try:
                return request()
            except TransientLLMError as exc:
                if attempt == self.max_attempts:
                    raise TransientLLMError(
                        f"{exc} (gave up after {attempt} attempts, try again later)"
                    ) from exc
                delay = self.base_delay_seconds * 2 ** (attempt - 1)
                logger.warning("Attempt %d failed (%s). Retrying in %.0f s.", attempt, exc, delay)
                self.sleep(delay)
        raise AssertionError("unreachable")  # the loop always returns or raises


class RetryingClient:
    """Wraps any LLMClient and applies a RetryPolicy to every request."""

    def __init__(
        self,
        inner: LLMClient,
        max_attempts: int,
        base_delay_seconds: float,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._inner = inner
        self._policy = RetryPolicy(max_attempts, base_delay_seconds, sleep)

    def generate(self, prompt: str, system_prompt: str | None = None) -> LLMResponse:
        return self._policy.call(lambda: self._inner.generate(prompt, system_prompt))

    def chat(
        self,
        messages: list[Message],
        tools: list[ToolSpec],
        system_prompt: str | None = None,
        require_tool_call: bool = False,
    ) -> ChatResponse:
        return self._policy.call(
            lambda: self._inner.chat(messages, tools, system_prompt, require_tool_call)
        )
