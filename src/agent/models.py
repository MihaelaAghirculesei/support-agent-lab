"""Data that goes into and comes out of the agent."""

from dataclasses import asdict, dataclass, field
from enum import StrEnum
from typing import Any


class Category(StrEnum):
    QUESTION = "question"  # general question about products, shipping, payment...
    ORDER = "order"  # status, change or cancellation of an existing order
    RETURN = "return"  # wants to send something back / get money back
    COMPLAINT = "complaint"  # something went wrong: damage, defect, bad service
    OTHER = "other"  # spam, off-topic, unclear


@dataclass(frozen=True)
class CustomerEmail:
    sender: str
    subject: str
    body: str


@dataclass(frozen=True)
class ToolStep:
    """One tool call made by the agent, kept for logging and debugging."""

    tool: str
    arguments: dict[str, Any]
    result: dict[str, Any]


@dataclass
class AgentResult:
    category: Category
    reply: str
    sources: list[str]  # section ids from search_docs, e.g. "versand#versandkosten"
    orders_checked: list[str]
    escalated: bool
    escalation_reason: str | None
    finished: bool  # False when the agent hit its step limit and we used the fallback
    steps: list[ToolStep] = field(default_factory=list)
    model: str = ""
    prompt_version: str = ""
    input_tokens: int = 0
    output_tokens: int = 0
    latency_seconds: float = 0.0  # model + tool time, without rate-limit pauses and retries

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "AgentResult":
        """Inverse of to_dict, used to read cached results back."""
        values = dict(data)
        values["category"] = Category(values["category"])
        values["steps"] = [ToolStep(**step) for step in values["steps"]]
        return cls(**values)
