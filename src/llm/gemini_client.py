"""Google Gemini implementation of the LLMClient contract (SDK: google-genai)."""

import time

import httpx2
from google import genai
from google.genai import errors, types

from llm.base import LLMError, LLMResponse, TransientLLMError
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
        started = time.perf_counter()
        try:
            response = self._client.models.generate_content(
                model=self._model, contents=prompt, config=config
            )
        except errors.APIError as exc:
            message = f"Gemini request failed ({exc.code}): {exc.message}"
            if exc.code in _TRANSIENT_STATUS_CODES:
                raise TransientLLMError(message) from exc
            raise LLMError(message) from exc
        except httpx2.TransportError as exc:  # timeout or network problem
            raise TransientLLMError(f"Gemini connection failed: {exc!r}") from exc
        latency = time.perf_counter() - started

        usage = response.usage_metadata
        return LLMResponse(
            text=response.text or "",
            model=self._model,
            input_tokens=(usage.prompt_token_count or 0) if usage else 0,
            output_tokens=(usage.candidates_token_count or 0) if usage else 0,
            latency_seconds=latency,
        )
