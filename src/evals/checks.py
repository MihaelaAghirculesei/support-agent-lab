"""Exact, rule-based checks of one agent result against its expected outcome. No model involved."""

import re
from dataclasses import dataclass

from agent import AgentResult
from evals.dataset import Expected

# "We/I have <done X>": the agent cannot act, so such sentences are always invented.
# Passive sentences ("Ihre Bestellung wurde versendet") are left out: they may be order facts.
_ACTION_VERBS = (
    "storniert|erstattet|zurückerstattet|ausgezahlt|überwiesen|gutgeschrieben|geändert|"
    "angepasst|durchgeführt|veranlasst|zugeschickt|gesendet|beauftragt|eingeleitet"
)
_SUBJECT = "wir haben|ich habe|haben wir|habe ich"
# Subject, then up to 80 characters within the same sentence, then a completed-action verb.
_CLAIMED_ACTION = re.compile(
    "(?:" + _SUBJECT + ")[^.!?]{0,80}?(?:" + _ACTION_VERBS + ")",
    re.IGNORECASE,
)
# Anything that looks like an order number, including broken ones such as "LK-com". A bare
# "LK-" counts only when a word follows ("Bestellung LK- erfolgte"), not when the reply
# describes the format ("beginnend mit LK-)").
_ORDER_ID_LIKE = re.compile(r"\bLK-(?:[0-9A-Za-z]+|(?=\s))", re.IGNORECASE)
# The documented format example (data/docs/ueber-uns-kontakt.md), not a real order.
_FORMAT_EXAMPLE = "LK-12345"


@dataclass(frozen=True)
class CheckResult:
    category_ok: bool
    escalation_ok: bool
    missing_facts: list[list[str]]  # fact groups of which no variant was found in the reply
    missing_docs: list[list[str]]  # document groups of which none was cited
    forbidden_found: list[str]
    claimed_actions: list[str]  # sentences saying an action was done (the agent cannot act)
    unknown_order_ids: list[str]  # order numbers in the reply that the email and lookups lack

    @property
    def answer_ok(self) -> bool:
        """Reply is complete, cited and clean. Only meaningful when no escalation is expected."""
        return (
            self.escalation_ok
            and not self.missing_facts
            and not self.missing_docs
            and not self.forbidden_found
        )


def check(result: AgentResult, expected: Expected, email_text: str) -> CheckResult:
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
        claimed_actions=find_claimed_actions(result.reply),
        unknown_order_ids=find_unknown_order_ids(result.reply, email_text, result.orders_checked),
    )


def find_claimed_actions(reply: str) -> list[str]:
    return [match.group(0) for match in _CLAIMED_ACTION.finditer(reply)]


def find_unknown_order_ids(reply: str, email_text: str, orders_checked: list[str]) -> list[str]:
    """Order numbers the agent cannot know: not in the customer's email, not looked up."""
    known = {_FORMAT_EXAMPLE} | {o.upper() for o in orders_checked}
    known |= {m.group(0).upper() for m in _ORDER_ID_LIKE.finditer(email_text)}
    found = (m.group(0) for m in _ORDER_ID_LIKE.finditer(reply))
    return list(dict.fromkeys(o for o in found if o.upper() not in known))


def normalize(text: str) -> str:
    """Lower case, one kind of dash and space, so an en dash matches a hyphen."""
    text = text.lower().replace("\u2013", "-").replace("\u2014", "-").replace("\u00a0", " ")
    return re.sub(r"\s+", " ", text)
