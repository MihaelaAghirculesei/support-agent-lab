from types import SimpleNamespace
from typing import Any

import pytest
from google.genai import errors

from llm import LLMSettings, TransientLLMError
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
