from pathlib import Path

import pytest

from retrieval import BM25Retriever, Chunk, load_chunks
from retrieval.bm25 import tokenize
from retrieval.documents import split_document

DOCS_DIR = Path(__file__).resolve().parents[1] / "data" / "docs"

MARKDOWN = """# Versand und Lieferzeiten

Stand: 1. November 2026

## Versandkosten
Innerhalb Deutschlands 4,90 €.

## Zoll (Schweiz)
Zollgebühren trägt der Kunde.
"""


def test_split_document_creates_one_chunk_per_section() -> None:
    chunks = split_document("versand", MARKDOWN)

    assert [c.section for c in chunks] == ["Versandkosten", "Zoll (Schweiz)"]
    assert chunks[0].doc_title == "Versand und Lieferzeiten"
    assert chunks[0].text == "Innerhalb Deutschlands 4,90 €."


def test_source_id_is_readable_and_ascii() -> None:
    chunk = Chunk("versand", "Versand", "Zoll (Schweiz) für Österreich", "...")

    assert chunk.source_id == "versand#zoll-schweiz-fuer-oesterreich"


def test_tokenize_lowercases_keeps_umlauts_and_drops_stopwords() -> None:
    assert tokenize("Ich möchte die Rücksendung, bitte!") == ["möchte", "rücksendung"]


@pytest.fixture(scope="module")
def retriever() -> BM25Retriever:
    return BM25Retriever(load_chunks(DOCS_DIR))


@pytest.mark.parametrize(
    ("query", "expected_doc"),
    [
        ("Wie lange dauert die Erstattung nach einer Rücksendung?", "rueckgabe-widerruf"),
        ("Das Paket kam beschädigt an", "transportschaden-reklamation"),
        ("Kann ich auf Rechnung bezahlen?", "zahlung"),
        ("Wie oft muss ich die Maschine entkalken?", "pflege-entkalkung"),
    ],
)
def test_search_finds_the_right_document(
    retriever: BM25Retriever, query: str, expected_doc: str
) -> None:
    top_hit = retriever.search(query, top_k=3)[0]

    assert top_hit.chunk.doc_id == expected_doc


def test_search_returns_nothing_for_unrelated_words(retriever: BM25Retriever) -> None:
    assert retriever.search("Quantenphysik Raumschiff", top_k=3) == []


def test_all_section_ids_are_unique() -> None:
    ids = [c.source_id for c in load_chunks(DOCS_DIR)]

    assert len(ids) == len(set(ids))
