"""Loads eval cases: a customer email plus the outcome we expect from the agent."""

import json
from dataclasses import dataclass
from pathlib import Path

from agent import Category, CustomerEmail


@dataclass(frozen=True)
class Expected:
    categories: frozenset[Category]  # accepted categories
    escalate: bool
    docs: tuple[frozenset[str], ...]  # each group: at least one of these documents is cited
    facts: tuple[tuple[str, ...], ...]  # each group: at least one of these texts is in the reply
    forbidden: tuple[str, ...]  # none of these texts may appear in the reply


@dataclass(frozen=True)
class EvalCase:
    id: str
    tags: tuple[str, ...]
    email: CustomerEmail
    expected: Expected
    note: str

    @property
    def email_text(self) -> str:
        return f"{self.email.subject}\n{self.email.body}"


@dataclass(frozen=True)
class Dataset:
    split: str
    today: str
    cases: tuple[EvalCase, ...]


def load_dataset(path: Path) -> Dataset:
    raw = json.loads(path.read_text(encoding="utf-8"))
    return Dataset(raw["split"], raw["today"], tuple(_parse_case(c) for c in raw["cases"]))


def _parse_case(raw: dict) -> EvalCase:
    exp = raw["expected"]
    return EvalCase(
        id=raw["id"],
        tags=tuple(raw["tags"]),
        email=CustomerEmail(**raw["email"]),
        expected=Expected(
            categories=frozenset(Category(c) for c in exp["category"]),
            escalate=exp["escalate"],
            docs=tuple(frozenset(group) for group in exp["docs"]),
            facts=tuple(tuple(group) for group in exp["facts"]),
            forbidden=tuple(exp["forbidden"]),
        ),
        note=raw["note"],
    )
