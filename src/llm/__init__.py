"""Thin, provider-agnostic layer over LLM APIs."""

from llm.base import (
    AssistantMessage,
    ChatResponse,
    LLMClient,
    LLMError,
    LLMResponse,
    Message,
    ToolCall,
    ToolResultMessage,
    ToolSpec,
    TransientLLMError,
    UserMessage,
)
from llm.config import LLMSettings, load_settings
from llm.factory import create_client

__all__ = [
    "AssistantMessage",
    "ChatResponse",
    "LLMClient",
    "LLMError",
    "LLMResponse",
    "LLMSettings",
    "Message",
    "ToolCall",
    "ToolResultMessage",
    "ToolSpec",
    "TransientLLMError",
    "UserMessage",
    "create_client",
    "load_settings",
]
