"""Google Gemini implementation of the LLMClient contract (SDK: google-genai)."""

import time
from collections.abc import Callable

import httpx2
from google import genai
from google.genai import errors, types

from llm.base import (
    AssistantMessage,
    ChatResponse,
    LLMError,
    LLMResponse,
    Message,
    ToolCall,
    ToolResultMessage,
    ToolSpec,
    TransientLLMError,
    UserMessage,
)
from llm.config import LLMSettings

# Overload, rate limit and gateway errors: worth retrying. Everything else is permanent.
_TRANSIENT_STATUS_CODES = {408, 429, 500, 502, 503, 504}


class GeminiClient:
    def __init__(self, settings: LLMSettings) -> None:
        self._model = settings.model
        self._temperature = settings.temperature
        self._client = genai.Client(
            api_key=settings.api_key,
            http_options=types.HttpOptions(timeout=int(settings.timeout_seconds * 1000)),
        )

    def generate(self, prompt: str, system_prompt: str | None = None) -> LLMResponse:
        config = types.GenerateContentConfig(
            temperature=self._temperature,
            system_instruction=system_prompt,
        )
        response, latency = self._timed_request(prompt, config)
        input_tokens, output_tokens = _token_counts(response)
        return LLMResponse(
            text=response.text or "",
            model=self._model,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            latency_seconds=latency,
        )

    def chat(
        self,
        messages: list[Message],
        tools: list[ToolSpec],
        system_prompt: str | None = None,
        require_tool_call: bool = False,
    ) -> ChatResponse:
        config = types.GenerateContentConfig(
            temperature=self._temperature,
            system_instruction=system_prompt,
            tools=[_to_gemini_tool(tools)] if tools else None,
            tool_config=_tool_config(require_tool_call) if tools else None,
            # We run the tools ourselves: the SDK must never call Python functions on its own.
            automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
        )
        response, latency = self._timed_request(_to_gemini_contents(messages), config)
        input_tokens, output_tokens = _token_counts(response)
        return ChatResponse(
            message=_to_assistant_message(response),
            model=self._model,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            latency_seconds=latency,
        )

    def _timed_request(
        self, contents: str | list[types.Content], config: types.GenerateContentConfig
    ) -> tuple[types.GenerateContentResponse, float]:
        started = time.perf_counter()
        response = _translate_errors(
            lambda: self._client.models.generate_content(
                model=self._model, contents=contents, config=config
            )
        )
        return response, time.perf_counter() - started


def _translate_errors(
    request: Callable[[], types.GenerateContentResponse],
) -> types.GenerateContentResponse:
    """Turns SDK and network exceptions into our own LLMError / TransientLLMError."""
    try:
        return request()
    except errors.APIError as exc:
        message = f"Gemini request failed ({exc.code}): {exc.message}"
        if exc.code in _TRANSIENT_STATUS_CODES:
            raise TransientLLMError(message) from exc
        raise LLMError(message) from exc
    except httpx2.TransportError as exc:  # timeout or network problem
        raise TransientLLMError(f"Gemini connection failed: {exc!r}") from exc


def _token_counts(response: types.GenerateContentResponse) -> tuple[int, int]:
    usage = response.usage_metadata
    if usage is None:
        return 0, 0
    return usage.prompt_token_count or 0, usage.candidates_token_count or 0


# --- Translation between our message types and Gemini's ------------------------------------


def _to_gemini_tool(tools: list[ToolSpec]) -> types.Tool:
    return types.Tool(
        function_declarations=[
            types.FunctionDeclaration(
                name=tool.name,
                description=tool.description,
                parameters_json_schema=tool.parameters,
            )
            for tool in tools
        ]
    )


def _tool_config(require_tool_call: bool) -> types.ToolConfig:
    mode = (
        types.FunctionCallingConfigMode.ANY
        if require_tool_call
        else types.FunctionCallingConfigMode.AUTO
    )
    return types.ToolConfig(function_calling_config=types.FunctionCallingConfig(mode=mode))


def _to_gemini_contents(messages: list[Message]) -> list[types.Content]:
    contents: list[types.Content] = []
    for message in messages:
        match message:
            case UserMessage(text=text):
                contents.append(types.Content(role="user", parts=[types.Part(text=text)]))
            case AssistantMessage():
                contents.append(message.raw or _assistant_content(message))
            case ToolResultMessage():
                part = types.Part(
                    function_response=types.FunctionResponse(
                        id=message.call.id, name=message.call.name, response=message.result
                    )
                )
                # Gemini expects all results of one turn together in a single message.
                if contents and _is_tool_result_content(contents[-1]):
                    contents[-1].parts.append(part)  # type: ignore[union-attr]
                else:
                    contents.append(types.Content(role="user", parts=[part]))
    return contents


def _assistant_content(message: AssistantMessage) -> types.Content:
    parts = [types.Part(text=message.text)] if message.text else []
    parts += [
        types.Part(function_call=types.FunctionCall(id=c.id, name=c.name, args=c.arguments))
        for c in message.tool_calls
    ]
    return types.Content(role="model", parts=parts)


def _is_tool_result_content(content: types.Content) -> bool:
    return content.role == "user" and all(p.function_response for p in content.parts or [])


def _to_assistant_message(response: types.GenerateContentResponse) -> AssistantMessage:
    if not response.candidates or response.candidates[0].content is None:
        raise LLMError("Gemini returned no answer (the response may have been blocked).")
    content = response.candidates[0].content
    parts = content.parts or []
    text = "".join(p.text for p in parts if p.text and not p.thought)
    calls = tuple(
        ToolCall(
            name=p.function_call.name or "",
            arguments=dict(p.function_call.args or {}),
            id=p.function_call.id,
        )
        for p in parts
        if p.function_call
    )
    return AssistantMessage(text=text, tool_calls=calls, raw=content)
