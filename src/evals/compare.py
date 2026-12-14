"""Builds the version comparison table (v1 → vN) from saved run files, so nobody copies numbers by
hand. Used by `uv run evals --compare` and, later, by the dashboard.

A version can be run several times: the model does not answer identically twice, even at
temperature 0. Repeated runs of one version are averaged, and the range of correct answers is
shown, so a difference between versions can be told apart from run-to-run noise.
"""

import json
from dataclasses import dataclass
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


@dataclass(frozen=True)
class VersionStats:
    """Headline numbers of one version; averages when the version was run several times."""

    label: str
    runs: int
    prompt_version: str
    search: str  # "bm25" or "embeddings"
    correct_answers: float
    correct_answers_min: float
    correct_answers_max: float
    invented_by_judge: float
    invented_reviewed: float  # judge flags a person marked as false alarms are removed
    correct_escalations: float
    missed_escalations: float  # per run
    unnecessary_escalations: float  # per run
    median_seconds: float
    cost_usd: float  # per email, at paid-tier list prices


def version_stats(runs: list[dict[str, Any]], reviews: dict[FlaggedClaim, str]) -> VersionStats:
    def avg(metric: str) -> float:
        return mean(run["metrics"][metric] for run in runs)

    config = runs[0]["config"]
    reviewed = [review_run(run, reviews) for run in runs]
    correct = [run["metrics"]["correct_answers"] for run in runs]
    return VersionStats(
        label=runs[0]["label"],
        runs=len(runs),
        prompt_version=config["prompt_version"],
        search=config["retriever"].split(":")[0],  # "embeddings:model:768" -> "embeddings"
        correct_answers=mean(correct),
        correct_answers_min=min(correct),
        correct_answers_max=max(correct),
        invented_by_judge=avg("invented_information"),
        invented_reviewed=mean(r.invented_after_review / r.cases for r in reviewed),
        correct_escalations=avg("correct_escalations"),
        missed_escalations=avg("missed_escalations"),
        unnecessary_escalations=avg("unnecessary_escalations"),
        median_seconds=avg("median_latency_seconds"),
        cost_usd=avg("avg_cost_usd"),
    )


def comparison_rows(
    versions: list[list[dict[str, Any]]], reviews: dict[FlaggedClaim, str]
) -> list[dict[str, str]]:
    return [_row(version_stats(runs, reviews)) for runs in versions]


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


def _row(stats: VersionStats) -> dict[str, str]:
    return {
        "Version": stats.label,
        "Runs": str(stats.runs),
        "Prompt": stats.prompt_version,
        "Search": stats.search,
        "Correct answers": _pct_with_range(stats),
        "Invented (judge)": _pct(stats.invented_by_judge),
        "Invented (reviewed)": _pct(stats.invented_reviewed),
        "Correct escalations": _pct(stats.correct_escalations),
        "Missed escalations": f"{round(stats.missed_escalations, 1):g}",  # 2 in 3 runs -> 0.7
        "Median time": f"{stats.median_seconds:.1f} s",
        "Cost / email": f"${stats.cost_usd:.4f}",
    }


def _pct_with_range(stats: VersionStats) -> str:
    if stats.runs == 1:
        return _pct(stats.correct_answers)
    low, high = stats.correct_answers_min, stats.correct_answers_max
    return f"{_pct(stats.correct_answers)} ({low:.0%}-{high:.0%})"


def _pct(value: float) -> str:
    return f"{value:.0%}"


def load_version_notes(path: Path) -> dict[str, str]:
    """What changed in each version, e.g. {"v3": "Search by meaning ..."}."""
    return json.loads(path.read_text(encoding="utf-8"))["versions"]
