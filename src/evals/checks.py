"""Exact, rule-based checks of one agent result against its expected outcome. No model involved."""

import re
from dataclasses import dataclass

from agent import AgentResult
from evals.dataset import Expected


@dataclass(frozen=True)
class CheckResult:
    category_ok: bool
    escalation_ok: bool
    missing_facts: list[list[str]]  # fact groups of which no variant was found in the reply
    missing_docs: list[list[str]]  # document groups of which none was cited
    forbidden_found: list[str]

    @property
    def answer_ok(self) -> bool:
        """Reply is complete, cited and clean. Only meaningful when no escalation is expected."""
        return (
            self.escalation_ok
            and not self.missing_facts
            and not self.missing_docs
            and not self.forbidden_found
        )


def check(result: AgentResult, expected: Expected) -> CheckResult:
    reply = normalize(result.reply)
    cited_docs = {source.split("#", 1)[0] for source in result.sources}
    return CheckResult(
        category_ok=result.category in expected.categories,
        escalation_ok=result.escalated == expected.escalate,
        missing_facts=[
            list(group)
            for group in expected.facts
            if not any(normalize(variant) in reply for variant in group)
        ],
        missing_docs=[sorted(group) for group in expected.docs if not group & cited_docs],
        forbidden_found=[text for text in expected.forbidden if normalize(text) in reply],
    )


def normalize(text: str) -> str:
    """Lower case, one kind of dash and space, so an en dash matches a hyphen."""
    text = text.lower().replace("\u2013", "-").replace("\u2014", "-").replace("\u00a0", " ")
    return re.sub(r"\s+", " ", text)
