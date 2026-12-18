"""The demo app runs headless with Streamlit's test runner: no browser, no model, no network."""

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

import agent
import agent.run_log
from agent import CustomerEmail, SupportAgent
from agent.orders import OrderRepository
from agent.prompts import PromptSet
from agent_fakes import CHUNK, ORDER, FakeRetriever, ScriptedClient, submit
from llm import ToolCall

VIEWS = Path(__file__).resolve().parents[1] / "app" / "views"
PROMPTS_DIR = Path(__file__).resolve().parents[1] / "prompts" / "agent"
# Cold imports (Altair, pandas) can take longer than the default 3 s on a CI machine.
TIMEOUT_SECONDS = 30


def _fake_agent(*turns: list[ToolCall]) -> SupportAgent:
    client = ScriptedClient(
        *turns
        or (
            [ToolCall("get_order", {"order_id": "LK-10002"})],
            [submit("order", sources=[CHUNK.source_id, "versand#versandkosten"])],
        )
    )
    return SupportAgent(
        client,
        FakeRetriever(),
        OrderRepository([ORDER]),
        PromptSet.load(PROMPTS_DIR, "v1"),
        max_steps=5,
        top_k=3,
        refund_threshold_eur=150,
        today="2026-12-04",
    )


def test_results_page_shows_four_headline_numbers_from_saved_runs() -> None:
    app = AppTest.from_file(str(VIEWS / "results.py"), default_timeout=TIMEOUT_SECONDS).run()

    assert not app.exception
    assert [m.label for m in app.metric] == [
        "Correct answers",
        "Invented information",
        "Correct escalations",
        "Time per answer",
    ]


def test_try_page_fills_an_example_and_shows_the_reply(monkeypatch: pytest.MonkeyPatch) -> None:
    logged: list[CustomerEmail] = []
    monkeypatch.setattr(agent, "build_agent", _fake_agent)
    monkeypatch.setattr(agent.run_log, "append_run", lambda _s, email, _r: logged.append(email))
    app = AppTest.from_file(str(VIEWS / "try_agent.py"), default_timeout=TIMEOUT_SECONDS).run()
    assert not app.exception

    app.selectbox(key="example").select_index(0).run()
    assert app.text_area(key="body").value
    app.button[0].click().run()

    assert not app.exception
    assert app.success[0].value.startswith("**Answered by the agent.**")
    assert app.metric[0].value == "Order"
    assert len(logged) == 1


def test_a_hand_over_is_not_repeated_as_a_proposed_action(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    escalate = ToolCall("escalate_to_human", {"reason": "Kunde ist sehr verärgert"})
    reply = submit("complaint").arguments | {
        "proposed_action": "other",
        "action_details": "Fall an Kolleg übergeben",
    }
    monkeypatch.setattr(
        agent, "build_agent", lambda: _fake_agent([escalate], [ToolCall("submit_reply", reply)])
    )
    monkeypatch.setattr(agent.run_log, "append_run", lambda *_args: None)
    app = AppTest.from_file(str(VIEWS / "try_agent.py"), default_timeout=TIMEOUT_SECONDS).run()

    app.text_area(key="body").set_value("UNMÖGLICH!!! Maschine kaputt")  # sent with the form
    app.button[0].click().run()

    assert not app.exception
    assert app.warning[0].value.startswith("**Handed to a person.**")
    assert not [box for box in app.info if "Proposed" in box.value]


def test_try_page_shows_the_agents_fixed_date(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AGENT_TODAY", "2026-12-04")
    app = AppTest.from_file(str(VIEWS / "try_agent.py"), default_timeout=TIMEOUT_SECONDS).run()

    assert not app.exception
    assert "The demo is set on **04.12.2026**" in app.caption[0].value
