"""Builds the version comparison table (v1 → vN) from saved run files, so nobody copies numbers by
hand. Used by `uv run evals --compare` and, later, by the dashboard.
"""

import json
from pathlib import Path
from typing import Any

from evals.judge_review import FlaggedClaim, review_run

COLUMNS = (
    "Version",
    "Prompt",
    "Search",
    "Correct answers",
    "Invented (judge)",
    "Invented (reviewed)",
    "Correct escalations",
    "Missed escalations",
    "Median time",
    "Cost / email",
)


def latest_runs(runs_dir: Path, split: str) -> list[dict[str, Any]]:
    """The newest run per version label, oldest version first."""
    runs = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(runs_dir.glob("*.json"))]
    newest: dict[str, dict[str, Any]] = {}
    for run in sorted((r for r in runs if r["split"] == split), key=lambda r: r["timestamp"]):
        newest[run["label"]] = run
    return sorted(newest.values(), key=lambda r: r["timestamp"])


def comparison_rows(
    runs: list[dict[str, Any]], reviews: dict[FlaggedClaim, str]
) -> list[dict[str, str]]:
    return [_row(run, reviews) for run in runs]


def to_markdown(rows: list[dict[str, str]]) -> str:
    lines = [
        "| " + " | ".join(COLUMNS) + " |",
        "|" + "|".join("---" for _ in COLUMNS) + "|",
    ]
    lines += ["| " + " | ".join(row[c] for c in COLUMNS) + " |" for row in rows]
    return "\n".join(lines)


def _row(run: dict[str, Any], reviews: dict[FlaggedClaim, str]) -> dict[str, str]:
    m, config = run["metrics"], run["config"]
    reviewed = review_run(run, reviews)
    return {
        "Version": run["label"],
        "Prompt": config["prompt_version"],
        "Search": config["retriever"].split(":")[0],  # "embeddings:model:768" -> "embeddings"
        "Correct answers": _pct(m["correct_answers"]),
        "Invented (judge)": _pct(m["invented_information"]),
        "Invented (reviewed)": _pct(reviewed.invented_after_review / reviewed.cases),
        "Correct escalations": _pct(m["correct_escalations"]),
        "Missed escalations": str(m["missed_escalations"]),
        "Median time": f"{m['median_latency_seconds']:.1f} s",
        "Cost / email": f"${m['avg_cost_usd']:.4f}",
    }


def _pct(value: float) -> str:
    return f"{value:.0%}"
