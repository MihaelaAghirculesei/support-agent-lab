from pathlib import Path

from agent import AgentResult, Category, CustomerEmail
from agent.models import ToolStep
from evals.judge import Judge, collect_evidence, parse_verdict
from llm import LLMResponse

PROMPT = Path(__file__).resolve().parents[1] / "prompts" / "judge" / "v1.md"

RESULT = AgentResult(
    category=Category.QUESTION,
    reply="Der Versand kostet 4,90 €.",
    sources=["versand#versandkosten"],
    orders_checked=[],
    escalated=False,
    escalation_reason=None,
    finished=True,
    steps=[
        ToolStep("search_docs", {"query": "Versand"}, {"results": [{"text": "4,90 €"}]}),
        ToolStep("submit_reply", {"reply": "..."}, {"accepted": True}),
    ],
)


class CannedClient:
    def __init__(self, answer: str) -> None:
        self.answer = answer
        self.prompts: list[str] = []

    def generate(self, prompt: str, system_prompt: str | None = None) -> LLMResponse:
        self.prompts.append(prompt)
        return LLMResponse(self.answer, "judge-model", 10, 10, 0.1)


def test_evidence_contains_only_lookup_results() -> None:
    evidence = collect_evidence(RESULT)

    assert "4,90 €" in evidence
    assert "accepted" not in evidence


def test_judge_fills_prompt_and_reads_verdict() -> None:
    client = CannedClient(
        '```json\n{"unsupported_claims": [], "tone": 5, "tone_reason": "ok"}\n```'
    )
    judge = Judge(client, PROMPT)

    verdict = judge.evaluate(
        judge.build_prompt(CustomerEmail("a@b.c", "Versand", "?"), RESULT, "2026-12-04")
    )

    assert verdict.tone == 5
    assert not verdict.invented_information
    assert "Der Versand kostet 4,90 €." in client.prompts[0]
    assert "2026-12-04" in client.prompts[0]
    assert "From: a@b.c" in client.prompts[0]


def test_unsupported_claims_mean_invented_information() -> None:
    verdict = parse_verdict('{"unsupported_claims": ["Lieferung in 24 h"], "tone": 4}')

    assert verdict.invented_information
    assert verdict.unsupported_claims == ["Lieferung in 24 h"]


def test_unreadable_answer_is_reported_not_hidden() -> None:
    verdict = parse_verdict("Sorry, I cannot help with that.")

    assert verdict.error is not None
    assert verdict.tone is None
