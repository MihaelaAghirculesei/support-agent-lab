from agent.models import ProposedAction
from agent.orders import OrderRepository
from agent.tools import Toolbox
from agent_fakes import CHUNK, ORDER, FakeRetriever, submit
from llm import ToolCall


def _toolbox(sender: str = "lukas.schneider@example.com") -> Toolbox:
    return Toolbox(
        FakeRetriever(),
        OrderRepository([ORDER]),
        sender,
        top_k=3,
        today="2026-12-04",
        refund_threshold_eur=150,
    )


def test_get_order_returns_details_to_the_customer_who_ordered() -> None:
    result = _toolbox(sender="Lukas.Schneider@example.com").execute(
        ToolCall("get_order", {"order_id": " lk-10002 "})
    )

    assert result["verified"] is True
    assert result["order"]["status"] == "Versendet"
    assert result["days_since"] == {"order": 3, "shipping": 2, "delivery": None}


def test_get_order_gives_dates_in_german_format() -> None:
    result = _toolbox(sender="lukas.schneider@example.com").execute(
        ToolCall("get_order", {"order_id": "LK-10002"})
    )

    assert result["order"]["order_date"] == "01.12.2026"
    assert result["order"]["shipped_date"] == "02.12.2026"
    assert result["order"]["delivered_date"] is None


def test_get_order_hides_details_from_other_senders() -> None:
    toolbox = _toolbox(sender="someone.else@example.com")

    result = toolbox.execute(ToolCall("get_order", {"order_id": "LK-10002"}))

    assert result["verified"] is False
    assert "order" not in result
    assert toolbox.orders_checked == ["LK-10002"]


def test_get_order_rejects_unknown_and_malformed_ids() -> None:
    toolbox = _toolbox()

    assert toolbox.execute(ToolCall("get_order", {"order_id": "LK-99999"}))["found"] is False
    assert "Invalid format" in toolbox.execute(ToolCall("get_order", {"order_id": "12"}))["message"]


def test_submit_keeps_only_sources_that_search_really_returned() -> None:
    toolbox = _toolbox()
    toolbox.execute(ToolCall("search_docs", {"query": "Sendungsnummer"}))

    result = toolbox.execute(submit(sources=[CHUNK.source_id, "invented#source"]))

    assert toolbox.submission is not None
    assert toolbox.submission.sources == [CHUNK.source_id]
    assert result["ignored_sources"] == ["invented#source"]


def test_bad_arguments_and_unknown_tools_become_errors_for_the_model() -> None:
    toolbox = _toolbox()

    assert "Invalid arguments" in toolbox.execute(submit(category="banana"))["error"]
    assert "Unknown tool" in toolbox.execute(ToolCall("delete_order", {}))["error"]
    assert toolbox.submission is None


def test_submit_records_the_proposed_action_for_a_human() -> None:
    toolbox = _toolbox()
    call = submit("order")
    args = call.arguments | {"proposed_action": "cancel_order", "action_details": "LK-10002"}

    toolbox.execute(ToolCall("submit_reply", args))

    assert toolbox.submission is not None
    assert toolbox.submission.proposed_action is ProposedAction.CANCEL_ORDER
    assert toolbox.submission.action_details == "LK-10002"


def test_submit_without_proposed_action_means_none() -> None:
    toolbox = _toolbox()

    toolbox.execute(submit("question"))

    assert toolbox.submission is not None
    assert toolbox.submission.proposed_action is ProposedAction.NONE


def test_submit_records_the_refund_amount_stated_by_the_model() -> None:
    toolbox = _toolbox()
    call = submit("return")

    toolbox.execute(ToolCall("submit_reply", call.arguments | {"refund_amount_eur": 79.0}))

    assert toolbox.submission is not None
    assert toolbox.submission.refund_amount_eur == 79.0


def test_negative_refund_amount_is_an_error_for_the_model() -> None:
    toolbox = _toolbox()
    call = submit("return")

    result = toolbox.execute(ToolCall("submit_reply", call.arguments | {"refund_amount_eur": -5}))

    assert "Invalid arguments" in result["error"]
    assert toolbox.submission is None


def _submit_refund(toolbox: Toolbox, amount: float) -> dict[str, object]:
    return toolbox.execute(
        ToolCall("submit_reply", submit("return").arguments | {"refund_amount_eur": amount})
    )


def test_refund_above_threshold_is_escalated_by_code_and_needs_a_holding_reply() -> None:
    toolbox = _toolbox()

    first = _submit_refund(toolbox, 1263.90)

    assert first["accepted"] is False
    assert toolbox.submission is None
    assert toolbox.escalation_reason == "Refund of 1263.90 EUR needs approval (above 150 EUR)."

    second = _submit_refund(toolbox, 1263.90)

    assert second["accepted"] is True
    assert toolbox.submission is not None


def test_refund_at_or_below_threshold_is_not_escalated() -> None:
    toolbox = _toolbox()

    assert _submit_refund(toolbox, 150)["accepted"] is True
    assert toolbox.escalation_reason is None


def test_refund_rule_keeps_the_reason_of_an_earlier_escalation() -> None:
    toolbox = _toolbox()
    toolbox.execute(ToolCall("escalate_to_human", {"reason": "Kunde droht mit Anwalt"}))

    assert _submit_refund(toolbox, 500)["accepted"] is True
    assert toolbox.escalation_reason == "Kunde droht mit Anwalt"
