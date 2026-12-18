"""The agent's tools: what the model may ask for, and the code that actually runs it.

A new Toolbox is created for every email, so it can remember what happened during that run
(which sections were found, which orders were checked, whether the case was escalated).
"""

from dataclasses import dataclass
from datetime import date
from typing import Any

from agent.models import Category, ProposedAction
from agent.orders import OrderRepository, is_valid_order_id, normalize_order_id
from llm import ToolCall, ToolSpec
from retrieval import Retriever

SEARCH_DOCS = ToolSpec(
    name="search_docs",
    description=(
        "Search the company documents (shipping, returns, warranty, products, prices, payment, "
        "subscription, contact...). Returns the best matching sections with their source_id. "
        "Use German keywords."
    ),
    parameters={
        "type": "object",
        "properties": {"query": {"type": "string", "description": "German search words"}},
        "required": ["query"],
    },
)

GET_ORDER = ToolSpec(
    name="get_order",
    description=(
        "Look up one order by its order number (format LK-12345): status, items, totals, "
        "shipping and payment details, and how many days ago it was ordered, shipped and "
        "delivered (use these numbers for every deadline)."
    ),
    parameters={
        "type": "object",
        "properties": {"order_id": {"type": "string", "description": "e.g. LK-10001"}},
        "required": ["order_id"],
    },
)

ESCALATE_TO_HUMAN = ToolSpec(
    name="escalate_to_human",
    description=(
        "Hand the case to a human colleague. Afterwards still call submit_reply with a short, "
        "polite message telling the customer that a colleague will get back to them."
    ),
    parameters={
        "type": "object",
        "properties": {"reason": {"type": "string", "description": "Why a human is needed"}},
        "required": ["reason"],
    },
)

SUBMIT_REPLY = ToolSpec(
    name="submit_reply",
    description="Hand in the final answer. Call this exactly once, as the last step.",
    parameters={
        "type": "object",
        "properties": {
            "category": {"type": "string", "enum": [c.value for c in Category]},
            "reply": {"type": "string", "description": "The email reply to the customer"},
            "sources": {
                "type": "array",
                "items": {"type": "string"},
                "description": "source_id of every document section the reply is based on",
            },
            "proposed_action": {
                "type": "string",
                "enum": [a.value for a in ProposedAction],
                "description": "Action a colleague should carry out (you cannot do it yourself)",
            },
            "action_details": {
                "type": "string",
                "description": "What exactly to do, e.g. which order or items",
            },
            "refund_amount_eur": {
                "type": "number",
                "description": (
                    "Money the customer gets back if the request goes ahead (refund, return, "
                    "withdrawal): the price of the items concerned plus any refundable shipping. "
                    "0 if no money is due or the rules refuse the request."
                ),
            },
        },
        "required": ["category", "reply", "sources", "refund_amount_eur"],
    },
)

ALL_TOOLS = [SEARCH_DOCS, GET_ORDER, ESCALATE_TO_HUMAN, SUBMIT_REPLY]


@dataclass(frozen=True)
class Submission:
    category: Category
    reply: str
    sources: list[str]
    proposed_action: ProposedAction = ProposedAction.NONE
    action_details: str = ""
    refund_amount_eur: float = 0.0


class Toolbox:
    def __init__(
        self,
        retriever: Retriever,
        orders: OrderRepository,
        sender: str,
        top_k: int,
        today: str,
        refund_threshold_eur: float,
    ) -> None:
        self._retriever = retriever
        self._orders = orders
        self._sender = sender.strip().lower()
        self._top_k = top_k
        self._today = date.fromisoformat(today)
        self._refund_threshold = refund_threshold_eur
        self.found_sources: set[str] = set()
        self.orders_checked: list[str] = []
        self.escalation_reason: str | None = None
        self.submission: Submission | None = None

    def execute(self, call: ToolCall) -> dict[str, Any]:
        handlers = {
            SEARCH_DOCS.name: self._search_docs,
            GET_ORDER.name: self._get_order,
            ESCALATE_TO_HUMAN.name: self._escalate_to_human,
            SUBMIT_REPLY.name: self._submit_reply,
        }
        handler = handlers.get(call.name)
        if handler is None:
            return {"error": f"Unknown tool '{call.name}'. Available: {', '.join(handlers)}."}
        try:
            return handler(call.arguments)
        except (KeyError, TypeError, ValueError) as exc:  # bad arguments from the model
            return {"error": f"Invalid arguments for {call.name}: {exc!r}"}

    def _search_docs(self, args: dict[str, Any]) -> dict[str, Any]:
        hits = self._retriever.search(str(args["query"]), self._top_k)
        self.found_sources.update(hit.chunk.source_id for hit in hits)
        return {
            "results": [
                {
                    "source_id": hit.chunk.source_id,
                    "document": hit.chunk.doc_title,
                    "section": hit.chunk.section,
                    "text": hit.chunk.text,
                }
                for hit in hits
            ]
        }

    def _get_order(self, args: dict[str, Any]) -> dict[str, Any]:
        order_id = normalize_order_id(str(args["order_id"]))
        if not is_valid_order_id(order_id):
            return {"found": False, "message": "Invalid format. Order numbers look like LK-12345."}
        order = self._orders.get(order_id)
        if order is None:
            return {"found": False, "message": f"No order {order_id} exists."}
        self.orders_checked.append(order_id)
        # Privacy: only the person who placed the order may see its details.
        if order["customer_email"].lower() != self._sender:
            return {
                "found": True,
                "verified": False,
                "message": (
                    "The sender's email address does not match this order. Do not reveal any "
                    "order details; ask the customer to write from the address used for the order."
                ),
            }
        return {
            "found": True,
            "verified": True,
            "order": _with_german_dates(order),
            "days_since": self._days_since(order),
        }

    def _days_since(self, order: dict[str, Any]) -> dict[str, int | None]:
        """Date arithmetic in code: language models often miscount days between dates."""
        return {
            event: (self._today - date.fromisoformat(order[field])).days if order[field] else None
            for event, field in (
                ("order", "order_date"),
                ("shipping", "shipped_date"),
                ("delivery", "delivered_date"),
            )
        }

    def _escalate_to_human(self, args: dict[str, Any]) -> dict[str, Any]:
        self.escalation_reason = str(args["reason"])
        return {"escalated": True, "next_step": "Call submit_reply with a short holding reply."}

    def _submit_reply(self, args: dict[str, Any]) -> dict[str, Any]:
        refund_amount = float(args.get("refund_amount_eur") or 0)
        if refund_amount < 0:
            raise ValueError("refund_amount_eur must not be negative")
        if refund_amount > self._refund_threshold and self.escalation_reason is None:
            return self._escalate_refund(refund_amount)
        cited = [str(s) for s in args.get("sources", [])]
        # Only sections that search_docs really returned in this run count as sources.
        valid = [s for s in dict.fromkeys(cited) if s in self.found_sources]
        self.submission = Submission(
            category=Category(args["category"]),
            reply=str(args["reply"]),
            sources=valid,
            proposed_action=ProposedAction(args.get("proposed_action") or "none"),
            action_details=str(args.get("action_details") or ""),
            refund_amount_eur=refund_amount,
        )
        ignored = [s for s in cited if s not in valid]
        return {"accepted": True, "ignored_sources": ignored}

    def _escalate_refund(self, amount: float) -> dict[str, Any]:
        """Business rule in code: a model may forget it, code cannot."""
        limit = f"{self._refund_threshold:g} EUR"
        self.escalation_reason = f"Refund of {amount:.2f} EUR needs approval (above {limit})."
        return {
            "accepted": False,
            "escalated": True,
            "message": (
                f"Refunds above {limit} need a colleague's approval, so the case has been handed "
                "to a colleague. Call submit_reply again with a short holding reply that "
                "promises no outcome, amount or payout."
            ),
        }


_DATE_FIELDS = ("order_date", "shipped_date", "delivered_date")


def _with_german_dates(order: dict[str, Any]) -> dict[str, Any]:
    """Dates as a German reply writes them (02.12.2026): the model copies dates as given."""
    return {
        key: date.fromisoformat(value).strftime("%d.%m.%Y")
        if key in _DATE_FIELDS and value
        else value
        for key, value in order.items()
    }
