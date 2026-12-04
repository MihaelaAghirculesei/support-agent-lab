"""Keeps a minimum pause between requests, to stay under the provider's per-minute limit."""

import time
from collections.abc import Callable

from llm.base import ChatResponse, LLMClient, LLMResponse, Message, ToolSpec


class ThrottledClient:
    """Wraps any LLMClient. With min_interval_seconds=4, at most 15 requests per minute go out."""

    def __init__(
        self,
        inner: LLMClient,
        min_interval_seconds: float,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._inner = inner
        self._min_interval = min_interval_seconds
        self._clock = clock
        self._sleep = sleep
        self._last_request: float | None = None

    def generate(self, prompt: str, system_prompt: str | None = None) -> LLMResponse:
        self._wait_for_turn()
        return self._inner.generate(prompt, system_prompt)

    def chat(
        self,
        messages: list[Message],
        tools: list[ToolSpec],
        system_prompt: str | None = None,
        require_tool_call: bool = False,
    ) -> ChatResponse:
        self._wait_for_turn()
        return self._inner.chat(messages, tools, system_prompt, require_tool_call)

    def _wait_for_turn(self) -> None:
        if self._last_request is not None:
            remaining = self._min_interval - (self._clock() - self._last_request)
            if remaining > 0:
                self._sleep(remaining)
        self._last_request = self._clock()
