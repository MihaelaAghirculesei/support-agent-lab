import json
from pathlib import Path

from agent import AgentResult, Category, CustomerEmail
from agent.run_log import append_run


def _result() -> AgentResult:
    return AgentResult(
        category=Category.QUESTION,
        reply="Guten Tag",
        sources=["versand#versandkosten"],
        orders_checked=[],
        escalated=False,
        escalation_reason=None,
        finished=True,
    )


def test_each_run_is_appended_as_one_json_line(tmp_path: Path) -> None:
    log = tmp_path / "logs" / "runs.jsonl"
    email = CustomerEmail("a@example.com", "Versand", "Was kostet der Versand?")

    append_run("app", email, _result(), log)
    append_run("examples/01.json", email, _result(), log)

    records = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]
    assert [r["source"] for r in records] == ["app", "examples/01.json"]
    assert records[0]["email"]["subject"] == "Versand"
    assert records[0]["result"]["sources"] == ["versand#versandkosten"]
