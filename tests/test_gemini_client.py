from types import SimpleNamespace
from typing import Any

import pytest
from google.genai import errors, types

from llm import LLMSettings, ToolResultMessage, ToolSpec, TransientLLMError, UserMessage
from llm.gemini_client import GeminiClient

SETTINGS = LLMSettings("gemini", "test-model", "fake-key", temperature=0.0, timeout_seconds=5)


class FakeModels:
    """Stands in for the Gemini API so tests are free and run offline."""

    def __init__(self) -> None:
        self.last_call: dict[str, Any] = {}

    def generate_content(self, **kwargs: Any) -> SimpleNamespace:
        self.last_call = kwargs
        usage = SimpleNamespace(prompt_token_count=12, candidates_token_count=7)
        return SimpleNamespace(text="Hallo!", usage_metadata=usage)


def test_generate_maps_sdk_response_to_llm_response(monkeypatch: pytest.MonkeyPatch) -> None:
    fake_models = FakeModels()
    client = GeminiClient(SETTINGS)
    monkeypatch.setattr(client, "_client", SimpleNamespace(models=fake_models))

    response = client.generate("Hi", system_prompt="Be nice")

    assert response.text == "Hallo!"
    assert (response.input_tokens, response.output_tokens) == (12, 7)
    assert fake_models.last_call["model"] == "test-model"
    assert fake_models.last_call["config"].system_instruction == "Be nice"


class OverloadedModels:
    def generate_content(self, **kwargs: Any) -> SimpleNamespace:
        raise errors.ServerError(503, {"error": {"message": "high demand"}})


def test_overload_is_reported_as_transient(monkeypatch: pytest.MonkeyPatch) -> None:
    client = GeminiClient(SETTINGS)
    monkeypatch.setattr(client, "_client", SimpleNamespace(models=OverloadedModels()))

    with pytest.raises(TransientLLMError, match="503"):
        client.generate("Hi")


class ToolCallingModels:
    """Answers the first request with a tool call, records every request."""

    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []

    def generate_content(self, **kwargs: Any) -> types.GenerateContentResponse:
        self.calls.append(kwargs)
        call = types.FunctionCall(id="c1", name="get_order", args={"order_id": "LK-10001"})
        return types.GenerateContentResponse(
            candidates=[
                types.Candidate(
                    content=types.Content(role="model", parts=[types.Part(function_call=call)])
                )
            ],
            usage_metadata=types.GenerateContentResponseUsageMetadata(
                prompt_token_count=30, candidates_token_count=5
            ),
        )


ORDER_TOOL = ToolSpec(
    name="get_order",
    description="Look up an order.",
    parameters={"type": "object", "properties": {"order_id": {"type": "string"}}},
)


def test_chat_returns_tool_calls_and_sends_results_back(monkeypatch: pytest.MonkeyPatch) -> None:
    fake_models = ToolCallingModels()
    client = GeminiClient(SETTINGS)
    monkeypatch.setattr(client, "_client", SimpleNamespace(models=fake_models))

    first = client.chat([UserMessage("Wo ist LK-10001?")], [ORDER_TOOL])
    call = first.message.tool_calls[0]
    assert (call.name, call.arguments, call.id) == ("get_order", {"order_id": "LK-10001"}, "c1")
    assert first.input_tokens == 30

    history = [
        UserMessage("Wo ist LK-10001?"),
        first.message,
        ToolResultMessage(call, {"status": "Versendet"}),
    ]
    client.chat(history, [ORDER_TOOL], require_tool_call=True)

    sent = fake_models.calls[-1]["contents"]
    assert [c.role for c in sent] == ["user", "model", "user"]
    assert sent[1] is first.message.raw  # original model turn is sent back unchanged
    assert sent[2].parts[0].function_response.response == {"status": "Versendet"}
    config = fake_models.calls[-1]["config"]
    assert config.tools[0].function_declarations[0].name == "get_order"
    assert config.tool_config.function_calling_config.mode == types.FunctionCallingConfigMode.ANY
