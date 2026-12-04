"""Command line: `uv run agent examples/emails/01_versandkosten.json` answers one email."""

import argparse
import json
import logging
import sys
from datetime import UTC, datetime
from pathlib import Path

from agent import AgentResult, CustomerEmail, build_agent
from agent.config import PROJECT_ROOT
from llm import LLMError

RUN_LOG = PROJECT_ROOT / "logs" / "agent_runs.jsonl"


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]  # umlauts on Windows
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s: %(message)s")
    parser = argparse.ArgumentParser(description="Answer customer emails with the support agent.")
    parser.add_argument(
        "emails", nargs="+", type=Path, help="JSON file(s) with sender, subject, body"
    )
    args = parser.parse_args()

    try:
        agent = build_agent()
        for path in args.emails:
            email = _read_email(path)
            result = agent.run(email)
            _print_result(path, result)
            _append_to_log(path, email, result)
    except (LLMError, FileNotFoundError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    return 0


def _read_email(path: Path) -> CustomerEmail:
    data = json.loads(path.read_text(encoding="utf-8"))
    missing = {"sender", "subject", "body"} - data.keys()
    if missing:
        raise ValueError(f"{path} is missing: {', '.join(sorted(missing))}")
    return CustomerEmail(data["sender"], data["subject"], data["body"])


def _print_result(path: Path, result: AgentResult) -> None:
    escalation = f"YES - {result.escalation_reason}" if result.escalated else "no"
    tools = ", ".join(step.tool for step in result.steps) or "-"
    print(f"\n=== {path.name} " + "=" * max(0, 60 - len(path.name)))
    print(f"Category  : {result.category}")
    print(f"Escalated : {escalation}")
    print(f"Sources   : {', '.join(result.sources) or '-'}")
    print(f"Orders    : {', '.join(result.orders_checked) or '-'}")
    print(f"Tools     : {tools}")
    print(
        f"Usage     : {result.input_tokens} tokens in / {result.output_tokens} out, "
        f"{result.latency_seconds:.1f} s, {result.model}, prompt {result.prompt_version}"
    )
    print(f"\n{result.reply}\n")


def _append_to_log(path: Path, email: CustomerEmail, result: AgentResult) -> None:
    """Every run is recorded: input, tool calls, output, time and tokens."""
    RUN_LOG.parent.mkdir(exist_ok=True)
    record = {
        "timestamp": datetime.now(UTC).isoformat(timespec="seconds"),
        "email_file": str(path),
        "email": email.__dict__,
        "result": result.to_dict(),
    }
    with RUN_LOG.open("a", encoding="utf-8") as log:
        log.write(json.dumps(record, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    sys.exit(main())
