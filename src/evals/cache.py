"""File cache for agent results and judge verdicts, so re-running evals does not spend quota.

A cache key covers everything that can change an answer: the email, the model and its
settings, and a fingerprint of the code, prompts and company data. Change any of them and
the old entries are simply not found any more.
"""

import hashlib
import json
from collections.abc import Iterable
from pathlib import Path
from typing import Any


class ResultCache:
    def __init__(self, directory: Path, enabled: bool = True) -> None:
        self._directory = directory
        self._enabled = enabled

    def get(self, key: str) -> dict[str, Any] | None:
        path = self._path(key)
        if not self._enabled or not path.exists():
            return None
        return json.loads(path.read_text(encoding="utf-8"))

    def put(self, key: str, value: dict[str, Any]) -> None:
        if not self._enabled:
            return
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(value, ensure_ascii=False, indent=1), encoding="utf-8")

    def _path(self, key: str) -> Path:
        return self._directory / key[:2] / f"{key}.json"


def make_key(*parts: Any) -> str:
    """Stable hash of any JSON-serialisable values."""
    payload = json.dumps(parts, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def fingerprint_files(root: Path, patterns: Iterable[str]) -> str:
    """Hash of the names and contents of all files matching the glob patterns under root."""
    digest = hashlib.sha256()
    files = sorted({path for pattern in patterns for path in root.glob(pattern) if path.is_file()})
    for path in files:
        digest.update(path.relative_to(root).as_posix().encode("utf-8"))
        digest.update(path.read_bytes().replace(b"\r\n", b"\n"))  # same hash on every OS
    return digest.hexdigest()[:16]
