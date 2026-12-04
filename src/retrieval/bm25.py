"""BM25 keyword search, written out in full so every step is visible (no extra dependency).

BM25 scores a chunk higher when it contains the query's words often (term frequency),
when those words are rare across all chunks (inverse document frequency), and it
slightly favours short chunks over long ones (length normalisation).
"""

import math
import re
from collections import Counter

from retrieval.base import SearchHit
from retrieval.documents import Chunk

# Very common German words carry no meaning for search (kept as plain text to stay readable).
_STOPWORDS = frozenset(
    """aber alle als am an auch auf aus bei bin bis bitte da dann das dass dem den der des die
    dies diese doch du durch ein eine einem einen einer es für hat habe haben hallo hier ich
    ihr ihre im in ist ja kann können mein meine mir mit nach nicht noch nur oder sehr sich
    sie sind so um und uns von vor war was wenn wie wir wird zu zum zur""".split()  # noqa: SIM905
)


def tokenize(text: str) -> list[str]:
    words = re.findall(r"[a-zäöüß0-9]+", text.lower())
    return [w for w in words if w not in _STOPWORDS and len(w) > 1]


class BM25Retriever:
    def __init__(self, chunks: list[Chunk], k1: float = 1.5, b: float = 0.75) -> None:
        self._chunks = chunks
        self._k1 = k1
        self._b = b
        # The headings are part of what a chunk is "about", so they are indexed too.
        self._term_counts = [
            Counter(tokenize(f"{c.doc_title} {c.section} {c.text}")) for c in chunks
        ]
        self._lengths = [sum(counts.values()) for counts in self._term_counts]
        self._avg_length = sum(self._lengths) / len(self._lengths)
        self._idf = self._inverse_document_frequency()

    def search(self, query: str, top_k: int) -> list[SearchHit]:
        query_terms = tokenize(query)
        scored = [
            SearchHit(chunk, self._score(query_terms, i)) for i, chunk in enumerate(self._chunks)
        ]
        ranked = sorted((hit for hit in scored if hit.score > 0), key=lambda h: -h.score)
        return ranked[:top_k]

    def _inverse_document_frequency(self) -> dict[str, float]:
        n = len(self._chunks)
        doc_freq = Counter(term for counts in self._term_counts for term in counts)
        return {t: math.log(1 + (n - df + 0.5) / (df + 0.5)) for t, df in doc_freq.items()}

    def _score(self, query_terms: list[str], index: int) -> float:
        counts = self._term_counts[index]
        length_ratio = self._lengths[index] / self._avg_length
        score = 0.0
        for term in query_terms:
            tf = counts.get(term, 0)
            if tf:
                saturation = (
                    tf * (self._k1 + 1) / (tf + self._k1 * (1 - self._b + self._b * length_ratio))
                )
                score += self._idf[term] * saturation
        return score
