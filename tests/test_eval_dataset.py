"""Guards the eval dataset itself: a wrong label would make every score wrong."""

import json
import re
from pathlib import Path

import pytest

from evals.dataset import Dataset, load_dataset

ROOT = Path(__file__).resolve().parents[1]
DATASET_DIR = ROOT / "evals" / "dataset"
DOC_IDS = {p.stem for p in (ROOT / "data" / "docs").glob("*.md")}
ORDER_IDS = {o["order_id"] for o in json.loads((ROOT / "data" / "orders.json").read_text("utf-8"))}
HARD_CASE_TAGS = {"ambiguous", "angry", "off_topic", "missing_info", "injection"}


@pytest.fixture(scope="module", params=["dev", "test"])
def dataset(request: pytest.FixtureRequest) -> Dataset:
    return load_dataset(DATASET_DIR / f"{request.param}.json")


def test_split_sizes() -> None:
    assert len(load_dataset(DATASET_DIR / "dev.json").cases) == 35
    assert len(load_dataset(DATASET_DIR / "test.json").cases) == 15


def test_ids_are_unique_across_splits() -> None:
    ids = [
        c.id for split in ("dev", "test") for c in load_dataset(DATASET_DIR / f"{split}.json").cases
    ]
    assert len(ids) == len(set(ids))


def test_expected_documents_exist(dataset: Dataset) -> None:
    for case in dataset.cases:
        for group in case.expected.docs:
            assert group <= DOC_IDS, f"{case.id}: unknown document in {group}"


def test_mentioned_orders_exist(dataset: Dataset) -> None:
    for case in dataset.cases:
        for order_id in re.findall(r"LK-\d{5}", case.email.body + case.email.subject):
            assert order_id in ORDER_IDS, f"{case.id}: unknown order {order_id}"


def test_every_case_has_something_to_check(dataset: Dataset) -> None:
    for case in dataset.cases:
        exp = case.expected
        assert exp.escalate or exp.facts or exp.forbidden, f"{case.id}: nothing to verify"
        assert case.note, f"{case.id}: explain why the label is right"


def test_each_split_covers_the_hard_cases(dataset: Dataset) -> None:
    tags = {tag for case in dataset.cases for tag in case.tags}
    assert tags >= HARD_CASE_TAGS, f"missing: {HARD_CASE_TAGS - tags}"
