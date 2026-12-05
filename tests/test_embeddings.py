from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from llm import LLMSettings
from llm.embeddings import EmbeddingSettings, EmbeddingTask, GeminiEmbedder
from retrieval import Chunk, EmbeddingRetriever, VectorCache

# Each text gets a vector from the words it contains: [versand, garantie, kaffee].
_VOCABULARY = ("versand", "garantie", "kaffee")


class KeywordEmbedder:
    """Deterministic stand-in for a real embedding model; counts its calls."""

    model = "fake-embed"
    dimensions = 3

    def __init__(self) -> None:
        self.calls: list[tuple[int, EmbeddingTask]] = []

    def embed(self, texts: list[str], task: EmbeddingTask) -> list[list[float]]:
        self.calls.append((len(texts), task))
        return [[float(word in t.lower()) + 0.01 for word in _VOCABULARY] for t in texts]


CHUNKS = [
    Chunk("versand", "Versand", "Versandkosten", "Der Versand kostet 4,90 €."),
    Chunk("garantie-reparatur", "Garantie", "Garantie", "3 Jahre Garantie."),
    Chunk("kaffeesortiment", "Kaffee", "Sorten", "Unser Kaffee."),
]


def test_search_ranks_by_meaning_and_returns_top_k(tmp_path: Path) -> None:
    retriever = EmbeddingRetriever(CHUNKS, KeywordEmbedder(), VectorCache(tmp_path, "fake", 3))

    hits = retriever.search("Frage zum Versand", top_k=2)

    assert hits[0].chunk.doc_id == "versand"
    assert len(hits) == 2
    assert hits[0].score > hits[1].score


def test_document_vectors_are_cached_on_disk(tmp_path: Path) -> None:
    first = KeywordEmbedder()
    EmbeddingRetriever(CHUNKS, first, VectorCache(tmp_path, "fake", 3))
    second = KeywordEmbedder()

    EmbeddingRetriever(CHUNKS, second, VectorCache(tmp_path, "fake", 3))

    assert first.calls == [(3, EmbeddingTask.DOCUMENT)]
    assert second.calls == []  # everything came from the cache file


class FakeEmbedModels:
    def __init__(self) -> None:
        self.requests: list[dict[str, Any]] = []

    def embed_content(self, **kwargs: Any) -> SimpleNamespace:
        self.requests.append(kwargs)
        return SimpleNamespace(
            embeddings=[SimpleNamespace(values=[1.0, 0.0]) for _ in kwargs["contents"]]
        )


def test_gemini_embedder_batches_and_sets_task_type(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = LLMSettings("gemini", "m", "fake-key", temperature=0.0, timeout_seconds=5)
    embedder = GeminiEmbedder(settings, EmbeddingSettings("embed-model", 2))
    fake = FakeEmbedModels()
    monkeypatch.setattr(embedder, "_client", SimpleNamespace(models=fake))

    vectors = embedder.embed([f"text {i}" for i in range(150)], EmbeddingTask.QUERY)

    assert len(vectors) == 150
    assert [len(r["contents"]) for r in fake.requests] == [100, 50]
    assert fake.requests[0]["config"].task_type == "RETRIEVAL_QUERY"
    assert fake.requests[0]["config"].output_dimensionality == 2
