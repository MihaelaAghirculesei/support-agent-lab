"""Every agent run is recorded in one JSON Lines file: input, tool calls, reply, tokens, time."""

import json
from datetime import UTC, datetime
from pathlib import Path

from agent.config import PROJECT_ROOT
from agent.models import AgentResult, CustomerEmail

RUN_LOG = PROJECT_ROOT / "logs" / "agent_runs.jsonl"


def append_run(
    source: str, email: CustomerEmail, result: AgentResult, path: Path = RUN_LOG
) -> None:
    """source says where the email came from, e.g. an example file or "app"."""
    path.parent.mkdir(exist_ok=True)
    record = {
        "timestamp": datetime.now(UTC).isoformat(timespec="seconds"),
        "source": source,
        "email": email.__dict__,
        "result": result.to_dict(),
    }
    with path.open("a", encoding="utf-8") as log:
        log.write(json.dumps(record, ensure_ascii=False) + "\n")
