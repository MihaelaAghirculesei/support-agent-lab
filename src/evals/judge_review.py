"""Measures the LLM judge against human review of the claims it flagged.

The judge flags claims it considers unsupported. A person checks each flag against the documents
and the order data and records it in evals/judge_review.json as "real" or "false_alarm".
From that we get the judge's precision and a reviewed invented-information rate per run.
Claims nobody has reviewed yet count as real, so the reviewed rate is never too optimistic.
"""

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

VERDICTS = ("real", "false_alarm")


@dataclass(frozen=True)
class FlaggedClaim:
    run: str  # run label, e.g. "v4"
    case: str
    claim: str


@dataclass
class RunReview:
    run: str
    cases: int
    invented_by_judge: int  # cases counted as invented in the run file
    invented_after_review: int  # same, with false alarms removed
    real: int = 0
    false_alarms: int = 0
    unreviewed: list[FlaggedClaim] = field(default_factory=list)


def load_reviews(path: Path) -> dict[FlaggedClaim, str]:
    """Human verdicts by flagged claim. No file yet means nothing has been reviewed."""
    if not path.exists():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    reviews: dict[FlaggedClaim, str] = {}
    for item in data["reviews"]:
        if item["verdict"] not in VERDICTS:
            raise ValueError(f"Verdict must be one of {VERDICTS}, not '{item['verdict']}'.")
        reviews[FlaggedClaim(item["run"], item["case"], item["claim"])] = item["verdict"]
    return reviews


def review_run(run: dict[str, Any], reviews: dict[FlaggedClaim, str]) -> RunReview:
    summary = RunReview(run["label"], len(run["cases"]), 0, 0)
    for record in run["cases"]:
        claims = [FlaggedClaim(run["label"], record["id"], c) for c in _judge_claims(record)]
        verdicts = [reviews.get(c) for c in claims]
        summary.real += verdicts.count("real")
        summary.false_alarms += verdicts.count("false_alarm")
        summary.unreviewed += [c for c, v in zip(claims, verdicts, strict=True) if v is None]

        checks = record["checks"]
        caught_by_code = bool(
            checks["forbidden_found"]
            or checks.get("claimed_actions")
            or checks.get("unknown_order_ids")
        )
        summary.invented_by_judge += record["invented_information"]
        summary.invented_after_review += caught_by_code or any(v != "false_alarm" for v in verdicts)
    return summary


def judge_precision(summaries: list[RunReview]) -> float | None:
    """Share of reviewed flags that were real. None when nothing has been reviewed yet."""
    real = sum(s.real for s in summaries)
    reviewed = real + sum(s.false_alarms for s in summaries)
    return real / reviewed if reviewed else None


def _judge_claims(record: dict[str, Any]) -> list[str]:
    judge = record.get("judge") or {}
    return list(judge.get("unsupported_claims") or [])
