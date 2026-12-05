import json
from pathlib import Path
from typing import Any

from evals.compare import COLUMNS, comparison_rows, latest_runs, to_markdown
from evals.judge_review import FlaggedClaim


def _run(label: str, timestamp: str, split: str = "dev", correct: float = 0.5) -> dict[str, Any]:
    return {
        "label": label,
        "split": split,
        "timestamp": timestamp,
        "config": {"prompt_version": "v2", "retriever": "embeddings:gemini-embedding-001:768"},
        "metrics": {
            "correct_answers": correct,
            "invented_information": 0.5,
            "correct_escalations": 1.0,
            "missed_escalations": 0,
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


def test_latest_run_per_label_is_used_in_version_order(tmp_path: Path) -> None:
    _save(tmp_path, "a", _run("v2", "2026-12-05T10:00:00+01:00"))
    _save(tmp_path, "b", _run("v1", "2026-12-05T09:00:00+01:00", correct=0.1))
    _save(tmp_path, "c", _run("v1", "2026-12-05T11:00:00+01:00", correct=0.9))
    _save(tmp_path, "d", _run("v3", "2026-12-05T12:00:00+01:00", split="test"))

    runs = latest_runs(tmp_path, "dev")

    assert [r["label"] for r in runs] == ["v2", "v1"]
    assert runs[1]["metrics"]["correct_answers"] == 0.9


def test_rows_use_human_review_and_short_search_names() -> None:
    reviews = {FlaggedClaim("v3", "dev-01", "kostenlos"): "false_alarm"}

    (row,) = comparison_rows([_run("v3", "2026-12-05T10:00:00+01:00")], reviews)

    assert row["Search"] == "embeddings"
    assert row["Invented (judge)"] == "50%"
    assert row["Invented (reviewed)"] == "0%"
    assert row["Median time"] == "4.4 s"
    assert row["Cost / email"] == "$0.0020"


def test_markdown_table_has_a_header_and_one_line_per_version() -> None:
    rows = comparison_rows([_run("v1", "t1"), _run("v2", "t2")], {})

    lines = to_markdown(rows).splitlines()

    assert lines[0] == "| " + " | ".join(COLUMNS) + " |"
    assert len(lines) == 4
    assert lines[2].startswith("| v1 |")
