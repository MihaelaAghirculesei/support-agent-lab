from pathlib import Path

from agent import AgentResult, Category
from agent.models import ToolStep
from evals.cache import ResultCache, fingerprint_files, make_key


def test_put_then_get_round_trips(tmp_path: Path) -> None:
    cache = ResultCache(tmp_path)
    key = make_key("email", {"model": "m"})

    assert cache.get(key) is None
    cache.put(key, {"reply": "Grüße"})
    assert cache.get(key) == {"reply": "Grüße"}


def test_disabled_cache_never_stores(tmp_path: Path) -> None:
    cache = ResultCache(tmp_path, enabled=False)
    cache.put("abc", {"x": 1})

    assert cache.get("abc") is None


def test_fingerprint_changes_when_a_file_changes(tmp_path: Path) -> None:
    prompt = tmp_path / "prompts" / "system.md"
    prompt.parent.mkdir()
    prompt.write_text("v1", encoding="utf-8")
    before = fingerprint_files(tmp_path, ["prompts/*.md"])

    prompt.write_text("v1 improved", encoding="utf-8")

    assert fingerprint_files(tmp_path, ["prompts/*.md"]) != before


def test_agent_result_survives_a_round_trip() -> None:
    result = AgentResult(
        category=Category.RETURN,
        reply="ok",
        sources=["a#b"],
        orders_checked=["LK-10001"],
        escalated=True,
        escalation_reason="refund",
        finished=True,
        steps=[ToolStep("get_order", {"order_id": "LK-10001"}, {"found": True})],
    )

    assert AgentResult.from_dict(result.to_dict()) == result


def test_results_cached_before_proposed_actions_existed_still_load() -> None:
    old = {
        "category": "order",
        "reply": "ok",
        "sources": [],
        "orders_checked": [],
        "escalated": False,
        "escalation_reason": None,
        "finished": True,
        "steps": [],
    }

    loaded = AgentResult.from_dict(old)
    assert loaded.proposed_action == "none"
    assert loaded.refund_amount_eur == 0.0
