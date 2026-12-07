"""Re-applies the current exact checks and metrics to saved runs, without calling any model.

Used when a new check is added (e.g. claimed actions), so that every version is measured by
the same rules. Agent replies and judge verdicts are taken from the run files unchanged.
"""

import json
from datetime import datetime
from pathlib import Path
from typing import Any

from agent import AgentResult
from agent.models import ToolStep
from evals.checks import check
from evals.dataset import EvalCase, load_dataset
from evals.judge import JudgeVerdict
from evals.metrics import CaseOutcome, Prices, compute_metrics


def rescore_run(path: Path, dataset_dir: Path) -> dict[str, Any]:
    run = json.loads(path.read_text(encoding="utf-8"))
    cases = {c.id: c for c in load_dataset(dataset_dir / f"{run['split']}.json").cases}
    outcomes = [_outcome(record, cases[record["id"]]) for record in run["cases"]]
    prices = Prices(**run["config"]["prices_usd_per_mtok"])

    run["metrics"] = compute_metrics(outcomes, prices)
    run["rescored_at"] = datetime.now().astimezone().isoformat(timespec="seconds")
    for record, outcome in zip(run["cases"], outcomes, strict=True):
        record["checks"] = {**_checks_dict(outcome), "answer_ok": outcome.checks.answer_ok}
        record["invented_information"] = outcome.invented_information
        record["passed"] = outcome.passed
    text = json.dumps(run, ensure_ascii=False, indent=2) + "\n"
    path.write_text(text, encoding="utf-8", newline="\n")
    return run


def _outcome(record: dict[str, Any], case: EvalCase) -> CaseOutcome:
    r = record["result"]
    result = AgentResult.from_dict(
        {
            "category": r["category"],
            "reply": r["reply"],
            "sources": r["sources"],
            "orders_checked": r["orders_checked"],
            "escalated": r["escalated"],
            "escalation_reason": r["escalation_reason"],
            "finished": r["finished"],
            "steps": [ToolStep(t["tool"], t["arguments"], {}).__dict__ for t in r["tools"]],
            "proposed_action": r.get("proposed_action", "none"),
            "action_details": r.get("action_details", ""),
            "refund_amount_eur": r.get("refund_amount_eur", 0.0),
            "input_tokens": r["input_tokens"],
            "output_tokens": r["output_tokens"],
            "latency_seconds": r["latency_seconds"],
        }
    )
    verdict = JudgeVerdict(**record["judge"]) if record["judge"] else None
    return CaseOutcome(case, result, check(result, case.expected, case.email_text), verdict)


def _checks_dict(outcome: CaseOutcome) -> dict[str, Any]:
    c = outcome.checks
    return {
        "category_ok": c.category_ok,
        "escalation_ok": c.escalation_ok,
        "missing_facts": c.missing_facts,
        "missing_docs": c.missing_docs,
        "forbidden_found": c.forbidden_found,
        "claimed_actions": c.claimed_actions,
        "unknown_order_ids": c.unknown_order_ids,
    }
