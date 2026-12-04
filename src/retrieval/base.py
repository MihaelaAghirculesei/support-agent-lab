"""Common contract for every search method (BM25 now, embeddings later)."""

from dataclasses import dataclass
from typing import Protocol

from retrieval.documents import Chunk


@dataclass(frozen=True)
class SearchHit:
    chunk: Chunk
    score: float


class Retriever(Protocol):
    def search(self, query: str, top_k: int) -> list[SearchHit]: ...
