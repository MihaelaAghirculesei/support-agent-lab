"""LLM-as-judge: a second model checks the reply for invented information and rates its tone.

Used only for what exact checks cannot measure. Its verdicts are cached like agent results.
"""

import json
import re
from dataclasses import dataclass
from pathlib import Path
from string import Template

from agent import AgentResult, CustomerEmail
from llm import LLMClient

# Only these tools return facts the reply may rely on.
_EVIDENCE_TOOLS = {"search_docs", "get_order"}


@dataclass(frozen=True)
class JudgeVerdict:
    unsupported_claims: list[str]
    tone: int | None
    tone_reason: str
    error: str | None = None  # set when the judge's answer could not be read

    @property
    def invented_information(self) -> bool:
        return bool(self.unsupported_claims)


class Judge:
    def __init__(self, client: LLMClient, prompt_path: Path) -> None:
        self._client = client
        self._template = Template(prompt_path.read_text(encoding="utf-8"))

    def build_prompt(self, email: CustomerEmail, result: AgentResult, today: str) -> str:
        return self._template.substitute(
            today=today,
            email=f"From: {email.sender}\nSubject: {email.subject}\n\n{email.body}",
            evidence=collect_evidence(result),
            reply=result.reply,
        )

    def evaluate(self, prompt: str) -> JudgeVerdict:
        return parse_verdict(self._client.generate(prompt).text)


def collect_evidence(result: AgentResult) -> str:
    blocks = [
        json.dumps(step.result, ensure_ascii=False)
        for step in result.steps
        if step.tool in _EVIDENCE_TOOLS
    ]
    return "\n\n".join(blocks) or "(no evidence: the assistant looked nothing up)"


def parse_verdict(text: str) -> JudgeVerdict:
    match = re.search(r"\{.*\}", text, re.DOTALL)  # tolerate ```json fences around the object
    try:
        data = json.loads(match.group(0)) if match else None
        claims = [str(c) for c in data["unsupported_claims"]]  # type: ignore[index]
        tone = int(data["tone"])  # type: ignore[index]
        if not 1 <= tone <= 5:
            raise ValueError(f"tone {tone} out of range")
        return JudgeVerdict(claims, tone, str(data.get("tone_reason", "")))  # type: ignore[union-attr]
    except (TypeError, KeyError, ValueError) as exc:
        return JudgeVerdict([], None, "", error=f"Unreadable judge answer ({exc!r}): {text[:200]}")
