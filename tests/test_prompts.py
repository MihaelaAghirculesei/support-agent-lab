from pathlib import Path

import pytest

from agent import CustomerEmail
from agent.prompts import PromptSet

PROMPTS_DIR = Path(__file__).resolve().parents[1] / "prompts" / "agent"
VERSIONS = sorted(p.name for p in PROMPTS_DIR.iterdir() if p.is_dir())


@pytest.mark.parametrize("version", VERSIONS)
def test_every_prompt_version_renders_without_leftover_placeholders(version: str) -> None:
    prompts = PromptSet.load(PROMPTS_DIR, version)
    email = CustomerEmail("kunde@example.com", "Frage", "Hallo, wie teuer ist der Versand?")

    system = prompts.system_prompt(refund_threshold_eur=150)
    user = prompts.user_prompt(email, today="2026-12-04")

    assert "$" not in system
    assert "$" not in user
    assert "2026-12-04" in user
    assert "Hallo, wie teuer ist der Versand?" in user


def test_unknown_prompt_version_lists_the_available_ones() -> None:
    with pytest.raises(FileNotFoundError, match="Available: v1"):
        PromptSet.load(PROMPTS_DIR, "v99")
