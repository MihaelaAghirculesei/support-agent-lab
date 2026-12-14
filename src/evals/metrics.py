"""Turns per-case outcomes into the headline numbers shown on the dashboard."""

import os
from collections import defaultdict
from dataclasses import dataclass
from statistics import mean, median
from typing import Any

from agent import AgentResult
from evals.checks import CheckResult
from evals.dataset import EvalCase
from evals.judge import JudgeVerdict


@dataclass(frozen=True)
class Prices:
    """Paid-tier list prices in USD per million tokens (the free tier itself costs nothing)."""

    input_per_mtok: float
    output_per_mtok: float

    @classmethod
    def from_env(cls) -> "Prices":
        return cls(
            input_per_mtok=float(os.getenv("LLM_PRICE_INPUT_USD_PER_MTOK", "0")),
            output_per_mtok=float(os.getenv("LLM_PRICE_OUTPUT_USD_PER_MTOK", "0")),
        )

    def cost(self, input_tokens: int, output_tokens: int) -> float:
        return (input_tokens * self.input_per_mtok + output_tokens * self.output_per_mtok) / 1e6


@dataclass(frozen=True)
class CaseOutcome:
    case: EvalCase
    result: AgentResult
    checks: CheckResult
    verdict: JudgeVerdict | None  # None when the judge was switched off

    @property
    def invented_information(self) -> bool:
        judged = self.verdict is not None and self.verdict.invented_information
        c = self.checks
        return judged or bool(c.forbidden_found or c.claimed_actions or c.unknown_order_ids)

    @property
    def passed(self) -> bool:
        """Every check is green: the case needs no human look."""
        answer_needed = not self.case.expected.escalate
        return (
            self.checks.category_ok
            and self.checks.escalation_ok
            and (self.checks.answer_ok or not answer_needed)
            and not self.invented_information
        )


def compute_metrics(outcomes: list[CaseOutcome], prices: Prices) -> dict[str, Any]:
    answerable = [o for o in outcomes if not o.case.expected.escalate]
    judged = [o for o in outcomes if o.verdict is not None and o.verdict.error is None]
    tones = [o.verdict.tone for o in judged if o.verdict and o.verdict.tone is not None]
    return {
        "cases": len(outcomes),
        "correct_answers": _rate([o.checks.answer_ok for o in answerable]),
        "invented_information": _rate([o.invented_information for o in outcomes]),
        "correct_escalations": _rate([o.checks.escalation_ok for o in outcomes]),
        "claimed_actions": sum(bool(o.checks.claimed_actions) for o in outcomes),
        "unknown_order_ids": sum(bool(o.checks.unknown_order_ids) for o in outcomes),
        "missed_escalations": sum(
            o.case.expected.escalate and not o.result.escalated for o in outcomes
        ),
        "unnecessary_escalations": sum(
            not o.case.expected.escalate and o.result.escalated for o in outcomes
        ),
        "category_accuracy": _rate([o.checks.category_ok for o in outcomes]),
        "all_checks_passed": _rate([o.passed for o in outcomes]),
        "avg_tone": round(mean(tones), 2) if tones else None,
        "judge_errors": sum(
            o.verdict is not None and o.verdict.error is not None for o in outcomes
        ),
        "unfinished_runs": sum(not o.result.finished for o in outcomes),
        # Median is the headline: one stalled request (e.g. laptop asleep) must not dominate.
        "median_latency_seconds": round(median(o.result.latency_seconds for o in outcomes), 2),
        "avg_latency_seconds": round(mean(o.result.latency_seconds for o in outcomes), 2),
        "avg_input_tokens": round(mean(o.result.input_tokens for o in outcomes)),
        "avg_output_tokens": round(mean(o.result.output_tokens for o in outcomes)),
        "avg_cost_usd": round(
            mean(prices.cost(o.result.input_tokens, o.result.output_tokens) for o in outcomes), 6
        ),
        "pass_rate_by_tag": _pass_rate_by_tag(outcomes),
    }


def _rate(values: list[bool]) -> float | None:
    return round(sum(values) / len(values), 3) if values else None


def _pass_rate_by_tag(outcomes: list[CaseOutcome]) -> dict[str, float | None]:
    by_tag: dict[str, list[bool]] = defaultdict(list)
    for outcome in outcomes:
        for tag in outcome.case.tags or ("plain",):
            by_tag[tag].append(outcome.passed)
    return {tag: _rate(values) for tag, values in sorted(by_tag.items())}
