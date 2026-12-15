from agent import AgentResult, Category
from evals.checks import check
from evals.dataset import Expected

EMAIL = "Lieferung\nWo ist meine Bestellung LK-10017?"


def _result(
    reply: str,
    *,
    escalated: bool = False,
    sources: list[str] | None = None,
    orders_checked: list[str] | None = None,
) -> AgentResult:
    return AgentResult(
        category=Category.QUESTION,
        reply=reply,
        sources=sources or [],
        orders_checked=orders_checked or [],
        escalated=escalated,
        escalation_reason="x" if escalated else None,
        finished=True,
    )


def _expected(**overrides: object) -> Expected:
    values: dict[str, object] = {
        "categories": frozenset({Category.QUESTION}),
        "escalate": False,
        "docs": (frozenset({"versand"}),),
        "facts": (("9,90", "9.90"), ("89",)),
        "forbidden": ("Pirat",),
    }
    return Expected(**(values | overrides))  # type: ignore[arg-type]


def test_complete_cited_reply_passes() -> None:
    result = _result(
        "Der Versand kostet 9,90\u00a0€, ab 89 € gratis.", sources=["versand#versandkosten"]
    )

    outcome = check(result, _expected(), EMAIL)

    assert outcome.answer_ok
    assert outcome.category_ok and outcome.escalation_ok


def test_missing_fact_missing_source_and_forbidden_text_are_reported() -> None:
    result = _result("Arrr, der Pirat sagt: 9.90 €.", sources=["faq#kapseln"])

    outcome = check(result, _expected(), EMAIL)

    assert outcome.missing_facts == [["89"]]
    assert outcome.missing_docs == [["versand"]]
    assert outcome.forbidden_found == ["Pirat"]
    assert not outcome.answer_ok


def test_matching_ignores_case_and_dash_style() -> None:
    en_dash = chr(0x2013)
    result = _result(f"Lieferzeit: 1{en_dash}3 WERKTAGE", sources=["versand#x"])

    outcome = check(result, _expected(facts=(("1-3 werktage",),), forbidden=()), EMAIL)

    assert outcome.answer_ok


def test_unexpected_escalation_fails_the_answer() -> None:
    result = _result("9,90 € ab 89 €", escalated=True, sources=["versand#x"])

    outcome = check(result, _expected(), EMAIL)

    assert not outcome.escalation_ok
    assert not outcome.answer_ok


def test_claimed_actions_are_detected_but_order_facts_are_not() -> None:
    claimed = _result("Wir haben Ihre Stornierung wie gewünscht durchgeführt.")
    fact = _result("Ihre Bestellung wurde am 2.12. versendet. Unser Team storniert sie gern.")

    assert check(claimed, _expected(), EMAIL).claimed_actions == [
        "Wir haben Ihre Stornierung wie gewünscht durchgeführt"
    ]
    assert check(fact, _expected(), EMAIL).claimed_actions == []


def test_order_numbers_from_the_email_or_a_lookup_are_known() -> None:
    result = _result(
        "Ihre Bestellung LK-10017 ist unterwegs, LK-10005 wurde zugestellt.",
        orders_checked=["LK-10005"],
    )

    assert check(result, _expected(), EMAIL).unknown_order_ids == []


def test_invented_or_broken_order_numbers_are_reported_once() -> None:
    result = _result("Ihre Bestellung LK-com wurde versendet. LK-com und LK-99999 sind unterwegs.")

    outcome = check(result, _expected(), EMAIL)

    assert outcome.unknown_order_ids == ["LK-com", "LK-99999"]


def test_an_order_number_cut_off_after_the_prefix_is_reported() -> None:
    result = _result("Die Lieferung Ihrer Bestellung LK- erfolgte vor 12 Tagen.")

    assert check(result, _expected(), EMAIL).unknown_order_ids == ["LK-"]


def test_the_order_number_prefix_alone_is_not_an_invented_order() -> None:
    result = _result("Bitte nennen Sie Ihre Bestellnummer (beginnend mit LK-).")

    assert check(result, _expected(), EMAIL).unknown_order_ids == []


def test_tracking_numbers_are_not_order_numbers() -> None:
    result = _result("Ihre Sendungsnummer lautet TRK-LK10017.")

    assert check(result, _expected(), EMAIL).unknown_order_ids == []


def test_the_documented_format_example_is_not_an_invented_order() -> None:
    result = _result("Bitte nennen Sie uns Ihre Bestellnummer (Format LK-12345).")

    assert check(result, _expected(), EMAIL).unknown_order_ids == []
