"""Runs the agent (and the judge) on every case, using the cache when possible."""

from collections.abc import Callable
from dataclasses import asdict

from agent import AgentResult, SupportAgent
from evals.cache import ResultCache, make_key
from evals.checks import check
from evals.dataset import EvalCase
from evals.judge import Judge, JudgeVerdict
from evals.metrics import CaseOutcome


class EvalRunner:
    def __init__(
        self,
        agent: SupportAgent,
        judge: Judge | None,
        cache: ResultCache,
        agent_fingerprint: str,
        judge_fingerprint: str,
        today: str,
    ) -> None:
        self._agent = agent
        self._judge = judge
        self._cache = cache
        self._agent_fingerprint = agent_fingerprint
        self._judge_fingerprint = judge_fingerprint
        self._today = today

    def run(
        self, cases: list[EvalCase], on_case_done: Callable[[CaseOutcome, bool], None]
    ) -> list[CaseOutcome]:
        outcomes = []
        for case in cases:
            result, from_cache = self._agent_result(case)
            verdict = self._verdict(case, result) if self._judge else None
            outcome = CaseOutcome(
                case, result, check(result, case.expected, case.email_text), verdict
            )
            on_case_done(outcome, from_cache)
            outcomes.append(outcome)
        return outcomes

    def _agent_result(self, case: EvalCase) -> tuple[AgentResult, bool]:
        key = make_key("agent", self._agent_fingerprint, asdict(case.email), self._today)
        cached = self._cache.get(key)
        if cached is not None:
            return AgentResult.from_dict(cached), True
        result = self._agent.run(case.email)
        self._cache.put(key, result.to_dict())
        return result, False

    def _verdict(self, case: EvalCase, result: AgentResult) -> JudgeVerdict:
        assert self._judge is not None
        prompt = self._judge.build_prompt(case.email, result, self._today)
        key = make_key("judge", self._judge_fingerprint, prompt)
        cached = self._cache.get(key)
        if cached is not None:
            return JudgeVerdict(**cached)
        verdict = self._judge.evaluate(prompt)
        if verdict.error is None:  # never cache a broken answer: retry it next time
            self._cache.put(key, asdict(verdict))
        return verdict
