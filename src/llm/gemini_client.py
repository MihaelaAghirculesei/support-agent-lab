"""Google Gemini implementation of the LLMClient contract (SDK: google-genai)."""

import time

from google import genai
from google.genai import errors, types

from llm.base import LLMError, LLMResponse
from llm.config import LLMSettings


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
        started = time.perf_counter()
        try:
            response = self._client.models.generate_content(
                model=self._model, contents=prompt, config=config
            )
        except errors.APIError as exc:
            raise LLMError(f"Gemini request failed ({exc.code}): {exc.message}") from exc
        latency = time.perf_counter() - started

        usage = response.usage_metadata
        return LLMResponse(
            text=response.text or "",
            model=self._model,
            input_tokens=(usage.prompt_token_count or 0) if usage else 0,
            output_tokens=(usage.candidates_token_count or 0) if usage else 0,
            latency_seconds=latency,
        )
