from pathlib import Path

from agent import AgentResult, Category, CustomerEmail
from evals.cache import ResultCache
from evals.dataset import EvalCase, Expected
from evals.metrics import Prices, compute_metrics
from evals.runner import EvalRunner


def _case(case_id: str, *, escalate: bool, facts: tuple[tuple[str, ...], ...] = ()) -> EvalCase:
    expected = Expected(frozenset({Category.QUESTION}), escalate, (), facts, ())
    return EvalCase(case_id, ("plain_tag",), CustomerEmail("a@b.c", case_id, "?"), expected, "n")


class FakeAgent:
    """Answers '9,90 €' and escalates only the email whose subject is 'esc'."""

    def __init__(self) -> None:
        self.calls = 0

    def run(self, email: CustomerEmail) -> AgentResult:
        self.calls += 1
        escalated = email.subject == "esc"
        return AgentResult(
            category=Category.QUESTION,
            reply="Der Versand kostet 9,90 €.",
            sources=[],
            orders_checked=[],
            escalated=escalated,
            escalation_reason="x" if escalated else None,
            finished=True,
            input_tokens=1_000,
            output_tokens=100,
            latency_seconds=2.0,
        )


CASES = [
    _case("ok", escalate=False, facts=(("9,90",),)),
    _case("wrong-fact", escalate=False, facts=(("4,90",),)),
    _case("esc", escalate=True),
    _case("missed", escalate=True),
]


def _runner(agent: FakeAgent, cache_dir: Path) -> EvalRunner:
    return EvalRunner(agent, None, ResultCache(cache_dir), "fp", "jfp", "2026-12-04")  # type: ignore[arg-type]


def test_metrics_follow_the_definitions(tmp_path: Path) -> None:
    outcomes = _runner(FakeAgent(), tmp_path).run(CASES, lambda *_: None)

    metrics = compute_metrics(outcomes, Prices(input_per_mtok=0.30, output_per_mtok=2.50))

    assert metrics["correct_answers"] == 0.5  # 1 of the 2 answerable cases
    assert metrics["correct_escalations"] == 0.75  # 'missed' was not escalated
    assert metrics["missed_escalations"] == 1
    assert metrics["unnecessary_escalations"] == 0
    assert metrics["invented_information"] == 0.0
    assert metrics["median_latency_seconds"] == 2.0
    assert metrics["avg_cost_usd"] == 0.00055  # 1000 * 0.30/1e6 + 100 * 2.50/1e6
    assert metrics["pass_rate_by_tag"] == {"plain_tag": 0.5}


def test_second_run_comes_from_the_cache(tmp_path: Path) -> None:
    agent = FakeAgent()
    _runner(agent, tmp_path).run(CASES, lambda *_: None)
    cached_flags: list[bool] = []

    _runner(agent, tmp_path).run(CASES, lambda _, from_cache: cached_flags.append(from_cache))

    assert agent.calls == len(CASES)  # no new agent calls
    assert cached_flags == [True] * len(CASES)
