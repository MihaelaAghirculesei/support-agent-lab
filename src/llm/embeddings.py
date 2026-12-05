"""Embeddings: turn texts into vectors whose distance reflects their meaning.

Kept apart from LLMClient because not every chat provider offers embeddings.
"""

import os
from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol

from dotenv import load_dotenv
from google import genai
from google.genai import types

from llm.base import LLMError
from llm.config import LLMSettings
from llm.gemini_client import translate_errors
from llm.retry import RetryPolicy

# Gemini accepts at most 100 texts per embedding request.
_MAX_BATCH = 100


class EmbeddingTask(StrEnum):
    QUERY = "query"  # a search question
    DOCUMENT = "document"  # a text to be found


_GEMINI_TASK_TYPES = {
    EmbeddingTask.QUERY: "RETRIEVAL_QUERY",
    EmbeddingTask.DOCUMENT: "RETRIEVAL_DOCUMENT",
}


class Embedder(Protocol):
    model: str
    dimensions: int

    def embed(self, texts: list[str], task: EmbeddingTask) -> list[list[float]]: ...


@dataclass(frozen=True)
class EmbeddingSettings:
    model: str
    dimensions: int


def load_embedding_settings() -> EmbeddingSettings:
    load_dotenv()
    model = os.getenv("EMBEDDING_MODEL", "").strip()
    if not model:
        raise LLMError("Missing setting 'EMBEDDING_MODEL' (needed for AGENT_RETRIEVER=embeddings).")
    return EmbeddingSettings(model, int(os.getenv("EMBEDDING_DIMENSIONS", "768")))


class GeminiEmbedder:
    def __init__(self, settings: LLMSettings, embedding: EmbeddingSettings) -> None:
        self.model = embedding.model
        self.dimensions = embedding.dimensions
        self._client = genai.Client(
            api_key=settings.api_key,
            http_options=types.HttpOptions(timeout=int(settings.timeout_seconds * 1000)),
        )

    def embed(self, texts: list[str], task: EmbeddingTask) -> list[list[float]]:
        config = types.EmbedContentConfig(
            task_type=_GEMINI_TASK_TYPES[task], output_dimensionality=self.dimensions
        )
        vectors: list[list[float]] = []
        for start in range(0, len(texts), _MAX_BATCH):
            batch = texts[start : start + _MAX_BATCH]
            response = translate_errors(
                "Gemini embedding",
                lambda b=batch: self._client.models.embed_content(
                    model=self.model, contents=b, config=config
                ),
            )
            vectors += [list(e.values or []) for e in response.embeddings or []]
        if len(vectors) != len(texts):
            raise LLMError(f"Expected {len(texts)} embeddings, got {len(vectors)}.")
        return vectors


class RetryingEmbedder:
    def __init__(self, inner: Embedder, policy: RetryPolicy) -> None:
        self._inner = inner
        self._policy = policy
        self.model = inner.model
        self.dimensions = inner.dimensions

    def embed(self, texts: list[str], task: EmbeddingTask) -> list[list[float]]:
        return self._policy.call(lambda: self._inner.embed(texts, task))


_PROVIDERS: dict[str, Callable[[LLMSettings, EmbeddingSettings], Embedder]] = {
    "gemini": GeminiEmbedder,
}


def create_embedder(settings: LLMSettings, embedding: EmbeddingSettings) -> Embedder:
    try:
        embedder_class = _PROVIDERS[settings.provider]
    except KeyError:
        raise LLMError(f"Provider '{settings.provider}' has no embedding support here.") from None
    policy = RetryPolicy(settings.max_attempts, settings.retry_base_delay_seconds)
    return RetryingEmbedder(embedder_class(settings, embedding), policy)
