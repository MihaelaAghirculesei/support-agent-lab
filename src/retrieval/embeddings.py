"""Semantic search: rank chunks by how close their meaning is to the query (cosine similarity).

Unlike BM25 it does not need matching words, so "Was kostet der Versand?" finds the section
"Versandkosten". Vectors are cached on disk: documents are embedded only once.
"""

import hashlib
import json
import math
from pathlib import Path

from llm.embeddings import Embedder, EmbeddingTask
from retrieval.base import SearchHit
from retrieval.documents import Chunk


class VectorCache:
    """A JSON file mapping hash(task, text) -> vector, one file per model and size."""

    def __init__(self, directory: Path, model: str, dimensions: int) -> None:
        self._path = directory / f"{model}-{dimensions}.json"
        self._vectors: dict[str, list[float]] = (
            json.loads(self._path.read_text(encoding="utf-8")) if self._path.exists() else {}
        )

    def get_or_embed(
        self, embedder: Embedder, texts: list[str], task: EmbeddingTask
    ) -> list[list[float]]:
        keys = [_key(task, text) for text in texts]
        missing = [text for key, text in zip(keys, texts, strict=True) if key not in self._vectors]
        if missing:
            for text, vector in zip(missing, embedder.embed(missing, task), strict=True):
                self._vectors[_key(task, text)] = vector
            self._save()
        return [self._vectors[key] for key in keys]

    def _save(self) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._path.write_text(json.dumps(self._vectors), encoding="utf-8")


class EmbeddingRetriever:
    def __init__(self, chunks: list[Chunk], embedder: Embedder, cache: VectorCache) -> None:
        self._chunks = chunks
        self._embedder = embedder
        self._cache = cache
        texts = [f"{c.doc_title} - {c.section}\n{c.text}" for c in chunks]
        self._vectors = [
            _normalize(v) for v in cache.get_or_embed(embedder, texts, EmbeddingTask.DOCUMENT)
        ]

    def search(self, query: str, top_k: int) -> list[SearchHit]:
        [query_vector] = self._cache.get_or_embed(self._embedder, [query], EmbeddingTask.QUERY)
        q = _normalize(query_vector)
        scored = [
            SearchHit(chunk, sum(a * b for a, b in zip(q, vector, strict=True)))
            for chunk, vector in zip(self._chunks, self._vectors, strict=True)
        ]
        return sorted(scored, key=lambda hit: -hit.score)[:top_k]


def _normalize(vector: list[float]) -> list[float]:
    """Unit length, so the dot product equals cosine similarity."""
    length = math.sqrt(sum(x * x for x in vector)) or 1.0
    return [x / length for x in vector]


def _key(task: EmbeddingTask, text: str) -> str:
    return hashlib.sha256(f"{task}\n{text}".encode()).hexdigest()
