"""Provider-agnostic contract that every LLM client must follow."""

from dataclasses import dataclass, field
from typing import Any, Protocol


@dataclass(frozen=True)
class LLMResponse:
    """Normalized answer from any provider, including what we need to measure cost and speed."""

    text: str
    model: str
    input_tokens: int
    output_tokens: int
    latency_seconds: float


# --- Tool calling -----------------------------------------------------------------------------


@dataclass(frozen=True)
class ToolSpec:
    """Describes a tool to the model: what it does and which arguments it takes (JSON Schema)."""

    name: str
    description: str
    parameters: dict[str, Any]


@dataclass(frozen=True)
class ToolCall:
    """The model asks us to run a tool with these arguments."""

    name: str
    arguments: dict[str, Any]
    id: str | None = None


@dataclass(frozen=True)
class UserMessage:
    text: str


@dataclass(frozen=True)
class AssistantMessage:
    """What the model said: text, tool calls, or both.

    `raw` keeps the provider's original message so it can be sent back unchanged
    (Gemini, for example, attaches signatures that must be returned in the history).
    """

    text: str = ""
    tool_calls: tuple[ToolCall, ...] = ()
    raw: Any = field(default=None, compare=False, repr=False)


@dataclass(frozen=True)
class ToolResultMessage:
    """Our answer to one ToolCall."""

    call: ToolCall
    result: dict[str, Any]


type Message = UserMessage | AssistantMessage | ToolResultMessage


@dataclass(frozen=True)
class ChatResponse:
    message: AssistantMessage
    model: str
    input_tokens: int
    output_tokens: int
    latency_seconds: float


# --- Client contract --------------------------------------------------------------------------


class LLMClient(Protocol):
    """Anything with these methods can be used by the agent, regardless of the provider."""

    def generate(self, prompt: str, system_prompt: str | None = None) -> LLMResponse: ...

    def chat(
        self,
        messages: list[Message],
        tools: list[ToolSpec],
        system_prompt: str | None = None,
        require_tool_call: bool = False,
    ) -> ChatResponse:
        """With require_tool_call=True the model must answer with a tool call, not plain text."""
        ...


class LLMError(RuntimeError):
    """Raised for any provider failure, with a message a human can act on."""


class TransientLLMError(LLMError):
    """A temporary failure (overload, rate limit, timeout): trying again later can succeed."""
