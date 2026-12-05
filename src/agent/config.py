"""Agent settings from the environment (.env), with sensible defaults."""

import os
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[2]
RETRIEVERS = ("bm25", "embeddings")


@dataclass(frozen=True)
class AgentSettings:
    prompt_version: str
    retriever: str  # one of RETRIEVERS
    max_steps: int
    top_k: int
    refund_threshold_eur: float
    today: str  # fixed in evals so results do not change from one day to the next
    docs_dir: Path = PROJECT_ROOT / "data" / "docs"
    orders_path: Path = PROJECT_ROOT / "data" / "orders.json"
    prompts_dir: Path = PROJECT_ROOT / "prompts" / "agent"
    vector_cache_dir: Path = PROJECT_ROOT / ".cache" / "embeddings"


def load_agent_settings() -> AgentSettings:
    load_dotenv()
    retriever = os.getenv("AGENT_RETRIEVER", "bm25").strip().lower()
    if retriever not in RETRIEVERS:
        raise ValueError(f"AGENT_RETRIEVER must be one of {RETRIEVERS}, not '{retriever}'.")
    return AgentSettings(
        prompt_version=os.getenv("AGENT_PROMPT_VERSION", "v1"),
        retriever=retriever,
        max_steps=int(os.getenv("AGENT_MAX_STEPS", "8")),
        top_k=int(os.getenv("AGENT_TOP_K", "3")),
        refund_threshold_eur=float(os.getenv("AGENT_REFUND_THRESHOLD_EUR", "150")),
        today=os.getenv("AGENT_TODAY") or date.today().isoformat(),
    )
