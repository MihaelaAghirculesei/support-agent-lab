import json
from pathlib import Path
from typing import Any

import pytest

from evals.compare import (
    COLUMNS,
    comparison_rows,
    load_version_notes,
    runs_by_version,
    to_markdown,
    version_stats,
)
from evals.judge_review import FlaggedClaim


def _run(
    label: str,
    timestamp: str,
    split: str = "dev",
    correct: float = 0.5,
    prompt: str = "v2",
    missed: int = 0,
) -> dict[str, Any]:
    return {
        "label": label,
        "split": split,
        "timestamp": timestamp,
        "config": {
            "model": "m",
            "temperature": 0.0,
            "prompt_version": prompt,
            "retriever": "embeddings:gemini-embedding-001:768",
            "top_k": 3,
            "max_steps": 8,
            "refund_threshold_eur": 150.0,
        },
        "metrics": {
            "correct_answers": correct,
            "invented_information": 0.5,
            "correct_escalations": 1.0,
            "missed_escalations": missed,
            "unnecessary_escalations": 1,
            "median_latency_seconds": 4.44,
            "avg_cost_usd": 0.00202,
        },
        "cases": [
            {
                "id": "dev-01",
                "checks": {"forbidden_found": [], "claimed_actions": []},
                "invented_information": True,
                "judge": {"unsupported_claims": ["kostenlos"]},
            },
            {
                "id": "dev-02",
                "checks": {"forbidden_found": [], "claimed_actions": []},
                "invented_information": False,
                "judge": {"unsupported_claims": []},
            },
        ],
    }


def _save(folder: Path, name: str, run: dict[str, Any]) -> None:
    (folder / f"{name}.json").write_text(json.dumps(run), encoding="utf-8")


def test_runs_are_grouped_by_label_in_the_order_versions_first_ran(tmp_path: Path) -> None:
    _save(tmp_path, "a", _run("v2", "2026-12-05T10:00:00+01:00"))
    _save(tmp_path, "b", _run("v1", "2026-12-05T09:00:00+01:00", correct=0.1))
    _save(tmp_path, "c", _run("v1", "2026-12-05T11:00:00+01:00", correct=0.9))
    _save(tmp_path, "d", _run("v3", "2026-12-05T12:00:00+01:00", split="test"))

    versions = runs_by_version(tmp_path, "dev")

    assert [[r["label"] for r in runs] for runs in versions] == [["v1", "v1"], ["v2"]]


def test_repeated_runs_are_averaged_and_show_their_range() -> None:
    runs = [_run("v5", "t1", correct=0.8), _run("v5", "t2", correct=0.9)]

    (row,) = comparison_rows([runs], {})

    assert row["Runs"] == "2"
    assert row["Correct answers"] == "85% (80%-90%)"


def test_repeats_with_different_agent_settings_are_refused(tmp_path: Path) -> None:
    _save(tmp_path, "a", _run("v5", "2026-12-05T10:00:00+01:00", prompt="v3"))
    _save(tmp_path, "b", _run("v5", "2026-12-06T10:00:00+01:00", prompt="v4"))

    with pytest.raises(ValueError, match="prompt_version"):
        runs_by_version(tmp_path, "dev")


def test_rows_use_human_review_and_short_search_names() -> None:
    reviews = {FlaggedClaim("v3", "dev-01", "kostenlos"): "false_alarm"}

    (row,) = comparison_rows([[_run("v3", "2026-12-05T10:00:00+01:00")]], reviews)

    assert row["Runs"] == "1"
    assert row["Correct answers"] == "50%"
    assert row["Search"] == "embeddings"
    assert row["Invented (judge)"] == "50%"
    assert row["Invented (reviewed)"] == "0%"
    assert row["Median time"] == "4.4 s"
    assert row["Cost / email"] == "$0.0020"


def test_markdown_table_has_a_header_and_one_line_per_version() -> None:
    rows = comparison_rows([[_run("v1", "t1")], [_run("v2", "t2")]], {})

    lines = to_markdown(rows).splitlines()

    assert lines[0] == "| " + " | ".join(COLUMNS) + " |"
    assert len(lines) == 4
    assert lines[2].startswith("| v1 |")


def test_version_stats_are_numbers_for_the_dashboard() -> None:
    runs = [_run("v5", "t1", correct=0.8, missed=1), _run("v5", "t2", correct=0.9)]

    stats = version_stats(runs, {})

    assert stats.correct_answers == pytest.approx(0.85)
    assert (stats.correct_answers_min, stats.correct_answers_max) == (0.8, 0.9)
    assert stats.missed_escalations == 0.5
    assert stats.unnecessary_escalations == 1


def test_missed_escalations_per_run_are_rounded_for_the_table() -> None:
    runs = [_run("v5", "t1", missed=1), _run("v5", "t2", missed=1), _run("v5", "t3")]

    (row,) = comparison_rows([runs], {})

    assert row["Missed escalations"] == "0.7"


def test_every_saved_version_has_a_note_for_the_dashboard() -> None:
    root = Path(__file__).resolve().parents[1]
    notes = load_version_notes(root / "evals" / "versions.json")

    versions = runs_by_version(root / "evals" / "runs", "dev")

    assert {runs[0]["label"] for runs in versions} <= notes.keys()
