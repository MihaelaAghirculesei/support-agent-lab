from agent import AgentResult, Category
from evals.checks import check
from evals.dataset import Expected


def _result(
    reply: str, *, escalated: bool = False, sources: list[str] | None = None
) -> AgentResult:
    return AgentResult(
        category=Category.QUESTION,
        reply=reply,
        sources=sources or [],
        orders_checked=[],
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

    outcome = check(result, _expected())

    assert outcome.answer_ok
    assert outcome.category_ok and outcome.escalation_ok


def test_missing_fact_missing_source_and_forbidden_text_are_reported() -> None:
    result = _result("Arrr, der Pirat sagt: 9.90 €.", sources=["faq#kapseln"])

    outcome = check(result, _expected())

    assert outcome.missing_facts == [["89"]]
    assert outcome.missing_docs == [["versand"]]
    assert outcome.forbidden_found == ["Pirat"]
    assert not outcome.answer_ok


def test_matching_ignores_case_and_dash_style() -> None:
    en_dash = chr(0x2013)
    result = _result(f"Lieferzeit: 1{en_dash}3 WERKTAGE", sources=["versand#x"])

    outcome = check(result, _expected(facts=(("1-3 werktage",),), forbidden=()))

    assert outcome.answer_ok


def test_unexpected_escalation_fails_the_answer() -> None:
    result = _result("9,90 € ab 89 €", escalated=True, sources=["versand#x"])

    outcome = check(result, _expected())

    assert not outcome.escalation_ok
    assert not outcome.answer_ok


def test_claimed_actions_are_detected_but_order_facts_are_not() -> None:
    claimed = _result("Wir haben Ihre Stornierung wie gewünscht durchgeführt.")
    fact = _result("Ihre Bestellung wurde am 2.12. versendet. Unser Team storniert sie gern.")

    assert check(claimed, _expected()).claimed_actions == [
        "Wir haben Ihre Stornierung wie gewünscht durchgeführt"
    ]
    assert check(fact, _expected()).claimed_actions == []
