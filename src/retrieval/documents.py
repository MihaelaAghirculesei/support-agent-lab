"""Loads the company documents and splits them into sections ("chunks") that can be searched."""

import re
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Chunk:
    """One section of a document: the unit we search, show to the model and cite."""

    doc_id: str  # file name without extension, e.g. "rueckgabe-widerruf"
    doc_title: str  # the document's "# " heading
    section: str  # the section's "## " heading
    text: str

    @property
    def source_id(self) -> str:
        """Stable, human-readable citation, e.g. 'rueckgabe-widerruf#erstattung'."""
        return f"{self.doc_id}#{_slug(self.section)}"


def load_chunks(docs_dir: Path) -> list[Chunk]:
    paths = sorted(docs_dir.glob("*.md"))
    if not paths:
        raise FileNotFoundError(f"No Markdown documents found in {docs_dir}")
    return [chunk for path in paths for chunk in split_document(path.stem, path.read_text("utf-8"))]


def split_document(doc_id: str, markdown: str) -> list[Chunk]:
    """Splits on '## ' headings. Text before the first one becomes an 'Allgemein' section."""
    title_match = re.search(r"^# (.+)$", markdown, re.MULTILINE)
    doc_title = title_match.group(1).strip() if title_match else doc_id
    body = markdown[title_match.end() :] if title_match else markdown

    chunks: list[Chunk] = []
    for i, block in enumerate(re.split(r"^## ", body, flags=re.MULTILINE)):
        if i == 0:
            section, text = "Allgemein", block
        else:
            section, _, text = block.partition("\n")
        text = text.strip()
        if _has_content(text):
            chunks.append(Chunk(doc_id, doc_title, section.strip(), text))
    return chunks


def _has_content(text: str) -> bool:
    """Skips intros that only hold a 'Stand: <date>' line."""
    return bool(re.sub(r"^Stand:.*$", "", text, flags=re.MULTILINE).strip())


def _slug(text: str) -> str:
    replacements = {"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss"}
    lowered = "".join(replacements.get(ch, ch) for ch in text.lower())
    return re.sub(r"[^a-z0-9]+", "-", lowered).strip("-")
