"""Loads LLM settings from the environment (.env), so no model name lives in the code."""

import os
from dataclasses import dataclass

from dotenv import load_dotenv

from llm.base import LLMError


@dataclass(frozen=True)
class LLMSettings:
    provider: str
    model: str
    api_key: str
    temperature: float
    timeout_seconds: float
    max_attempts: int = 4
    retry_base_delay_seconds: float = 2.0
    min_seconds_between_requests: float = 0.0


def _require(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        raise LLMError(f"Missing setting '{name}'. Copy .env.example to .env and fill it in.")
    return value


def load_settings() -> LLMSettings:
    load_dotenv()
    provider = _require("LLM_PROVIDER").lower()
    return LLMSettings(
        provider=provider,
        model=_require("LLM_MODEL"),
        api_key=_require(f"{provider.upper()}_API_KEY"),
        temperature=float(os.getenv("LLM_TEMPERATURE", "0.0")),
        timeout_seconds=float(os.getenv("LLM_TIMEOUT_SECONDS", "60")),
        max_attempts=int(os.getenv("LLM_MAX_ATTEMPTS", "4")),
        retry_base_delay_seconds=float(os.getenv("LLM_RETRY_BASE_DELAY_SECONDS", "2")),
        min_seconds_between_requests=float(os.getenv("LLM_MIN_SECONDS_BETWEEN_REQUESTS", "0")),
    )
