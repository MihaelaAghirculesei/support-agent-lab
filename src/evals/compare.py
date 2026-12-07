"""Builds the version comparison table (v1 → vN) from saved run files, so nobody copies numbers by
hand. Used by `uv run evals --compare` and, later, by the dashboard.

A version can be run several times: the model does not answer identically twice, even at
temperature 0. Repeated runs of one version are averaged, and the range of correct answers is
shown, so a difference between versions can be told apart from run-to-run noise.
"""

import json
from pathlib import Path
from statistics import mean
from typing import Any

from evals.judge_review import FlaggedClaim, review_run

COLUMNS = (
    "Version",
    "Runs",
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

# Settings that change the agent's behaviour: repeats of one version must share them.
_AGENT_SETTINGS = (
    "model",
    "temperature",
    "prompt_version",
    "retriever",
    "top_k",
    "max_steps",
    "refund_threshold_eur",
)


def runs_by_version(runs_dir: Path, split: str) -> list[list[dict[str, Any]]]:
    """All runs of the split grouped by version label, in the order the versions first ran."""
    runs = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(runs_dir.glob("*.json"))]
    groups: dict[str, list[dict[str, Any]]] = {}
    for run in sorted((r for r in runs if r["split"] == split), key=lambda r: r["timestamp"]):
        groups.setdefault(run["label"], []).append(run)
    for label, group in groups.items():
        _require_same_settings(label, group)
    return list(groups.values())


def comparison_rows(
    versions: list[list[dict[str, Any]]], reviews: dict[FlaggedClaim, str]
) -> list[dict[str, str]]:
    return [_row(runs, reviews) for runs in versions]


def to_markdown(rows: list[dict[str, str]]) -> str:
    lines = [
        "| " + " | ".join(COLUMNS) + " |",
        "|" + "|".join("---" for _ in COLUMNS) + "|",
    ]
    lines += ["| " + " | ".join(row[c] for c in COLUMNS) + " |" for row in rows]
    return "\n".join(lines)


def _require_same_settings(label: str, runs: list[dict[str, Any]]) -> None:
    first = {k: runs[0]["config"][k] for k in _AGENT_SETTINGS}
    for run in runs[1:]:
        other = {k: run["config"][k] for k in _AGENT_SETTINGS}
        if other != first:
            changed = sorted(k for k in first if first[k] != other[k])
            raise ValueError(
                f"Runs labelled {label!r} use different settings ({', '.join(changed)}). "
                "Give a changed agent a new version label."
            )


def _row(runs: list[dict[str, Any]], reviews: dict[FlaggedClaim, str]) -> dict[str, str]:
    config = runs[0]["config"]

    def avg(metric: str) -> float:
        return mean(run["metrics"][metric] for run in runs)

    reviewed = [review_run(run, reviews) for run in runs]
    correct = [run["metrics"]["correct_answers"] for run in runs]
    return {
        "Version": runs[0]["label"],
        "Runs": str(len(runs)),
        "Prompt": config["prompt_version"],
        "Search": config["retriever"].split(":")[0],  # "embeddings:model:768" -> "embeddings"
        "Correct answers": _pct_with_range(correct),
        "Invented (judge)": _pct(avg("invented_information")),
        "Invented (reviewed)": _pct(mean(r.invented_after_review / r.cases for r in reviewed)),
        "Correct escalations": _pct(avg("correct_escalations")),
        "Missed escalations": f"{avg('missed_escalations'):g}",
        "Median time": f"{avg('median_latency_seconds'):.1f} s",
        "Cost / email": f"${avg('avg_cost_usd'):.4f}",
    }


def _pct_with_range(values: list[float]) -> str:
    if len(values) == 1:
        return _pct(values[0])
    return f"{_pct(mean(values))} ({min(values):.0%}-{max(values):.0%})"


def _pct(value: float) -> str:
    return f"{value:.0%}"
