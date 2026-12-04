"""Loads versioned prompt files from prompts/agent/<version>/ and fills in their $placeholders."""

from dataclasses import dataclass
from pathlib import Path
from string import Template

from agent.models import CustomerEmail


@dataclass(frozen=True)
class PromptSet:
    version: str
    system: Template
    user: Template

    @classmethod
    def load(cls, prompts_dir: Path, version: str) -> "PromptSet":
        folder = prompts_dir / version
        if not folder.is_dir():
            available = ", ".join(sorted(p.name for p in prompts_dir.iterdir() if p.is_dir()))
            raise FileNotFoundError(f"Prompt version '{version}' not found. Available: {available}")
        return cls(
            version=version,
            system=Template((folder / "system.md").read_text(encoding="utf-8")),
            user=Template((folder / "user.md").read_text(encoding="utf-8")),
        )

    def system_prompt(self, refund_threshold_eur: float) -> str:
        return self.system.substitute(refund_threshold=f"{refund_threshold_eur:g}")

    def user_prompt(self, email: CustomerEmail, today: str) -> str:
        return self.user.substitute(
            today=today,
            sender=_fence(email.sender),
            subject=_fence(email.subject),
            body=_fence(email.body),
        )


def _fence(text: str) -> str:
    """Stops a customer from closing the <email> block early and adding fake instructions."""
    return text.replace("<email>", "(email)").replace("</email>", "(/email)")
