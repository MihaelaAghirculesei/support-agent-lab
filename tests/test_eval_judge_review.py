import json
from pathlib import Path
from typing import Any

import pytest

from evals.judge_review import FlaggedClaim, judge_precision, load_reviews, review_run


def _record(case: str, claims: list[str], *, claimed_actions: bool = False) -> dict[str, Any]:
    return {
        "id": case,
        "checks": {"forbidden_found": [], "claimed_actions": ["x"] if claimed_actions else []},
        "invented_information": bool(claims) or claimed_actions,
        "judge": {"unsupported_claims": claims},
    }


RUN = {
    "label": "v9",
    "cases": [
        _record("dev-01", ["kostenlos"]),  # reviewed: false alarm
        _record("dev-02", ["2004"]),  # reviewed: real
        _record("dev-03", ["neu"]),  # not reviewed
        _record("dev-04", [], claimed_actions=True),  # caught by code, judge silent
        _record("dev-05", []),
    ],
}
REVIEWS = {
    FlaggedClaim("v9", "dev-01", "kostenlos"): "false_alarm",
    FlaggedClaim("v9", "dev-02", "2004"): "real",
}


def test_false_alarms_are_removed_and_unreviewed_flags_count_as_real() -> None:
    summary = review_run(RUN, REVIEWS)

    assert (summary.real, summary.false_alarms) == (1, 1)
    assert summary.unreviewed == [FlaggedClaim("v9", "dev-03", "neu")]
    assert summary.invented_by_judge == 4
    assert summary.invented_after_review == 3  # dev-02, dev-03 (unreviewed), dev-04 (code)


def test_precision_is_the_share_of_reviewed_flags_that_were_real() -> None:
    assert judge_precision([review_run(RUN, REVIEWS)]) == 0.5
    assert judge_precision([review_run(RUN, {})]) is None


def test_reviews_with_an_unknown_verdict_are_rejected(tmp_path: Path) -> None:
    path = tmp_path / "review.json"
    review = {"run": "v1", "case": "dev-01", "claim": "x", "verdict": "maybe"}
    path.write_text(json.dumps({"reviews": [review]}), encoding="utf-8")

    with pytest.raises(ValueError, match="Verdict must be one of"):
        load_reviews(path)


def test_missing_review_file_means_nothing_reviewed(tmp_path: Path) -> None:
    assert load_reviews(tmp_path / "missing.json") == {}


def test_review_file_in_the_repo_is_valid() -> None:
    path = Path(__file__).resolve().parents[1] / "evals" / "judge_review.json"

    assert load_reviews(path)
