import json
from pathlib import Path

from evals.rescore import rescore_run

DATASET_DIR = Path(__file__).resolve().parents[1] / "evals" / "dataset"


def _run_file(tmp_path: Path, reply: str) -> Path:
    record = {
        "id": "dev-14",  # cancellation of LK-10003: answerable, facts 'kostenlos'/'möglich'
        "result": {
            "category": "order",
            "escalated": False,
            "escalation_reason": None,
            "sources": ["bestellung-status-aendern#bestellung-stornieren"],
            "orders_checked": ["LK-10003"],
            "tools": [{"tool": "get_order", "arguments": {"order_id": "LK-10003"}}],
            "finished": True,
            "reply": reply,
            "input_tokens": 1000,
            "output_tokens": 100,
            "latency_seconds": 3.0,
        },
        "judge": {"unsupported_claims": [], "tone": 5, "tone_reason": "ok", "error": None},
    }
    run = {
        "split": "dev",
        "config": {"prices_usd_per_mtok": {"input_per_mtok": 0.3, "output_per_mtok": 2.5}},
        "metrics": {},
        "cases": [record],
    }
    path = tmp_path / "run.json"
    path.write_text(json.dumps(run), encoding="utf-8")
    return path


def test_rescore_applies_new_checks_to_saved_replies(tmp_path: Path) -> None:
    path = _run_file(tmp_path, "Die Stornierung ist kostenlos. Wir haben sie bereits durchgeführt.")

    run = rescore_run(path, DATASET_DIR)

    assert run["metrics"]["claimed_actions"] == 1
    assert run["metrics"]["invented_information"] == 1.0
    assert run["cases"][0]["passed"] is False
    assert json.loads(path.read_text(encoding="utf-8"))["rescored_at"]


def test_rescore_keeps_clean_replies_clean(tmp_path: Path) -> None:
    path = _run_file(
        tmp_path, "Die Stornierung ist kostenlos möglich. Unser Team kümmert sich darum."
    )

    run = rescore_run(path, DATASET_DIR)

    assert run["metrics"]["claimed_actions"] == 0
    assert run["cases"][0]["passed"] is True
