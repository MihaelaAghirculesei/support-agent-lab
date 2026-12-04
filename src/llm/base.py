"""Provider-agnostic contract that every LLM client must follow."""

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class LLMResponse:
    """Normalized answer from any provider, including what we need to measure cost and speed."""

    text: str
    model: str
    input_tokens: int
    output_tokens: int
    latency_seconds: float


class LLMClient(Protocol):
    """Anything with this method can be used by the agent, regardless of the provider."""

    def generate(self, prompt: str, system_prompt: str | None = None) -> LLMResponse: ...


class LLMError(RuntimeError):
    """Raised for any provider failure, with a message a human can act on."""


class TransientLLMError(LLMError):
    """A temporary failure (overload, rate limit, timeout): trying again later can succeed."""
