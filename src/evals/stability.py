"""Finds unstable cases: emails that pass in one run of a version and fail in another.

The model does not answer identically twice, so a version's score hides which emails it gets
right only sometimes. Those are the cases to read first when looking for a real weakness.
"""

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class UnstableCase:
    version: str
    case: str
    passed: int  # runs in which every check was green
    runs: int


def unstable_cases(versions: list[list[dict[str, Any]]]) -> list[UnstableCase]:
    """Cases with mixed results across the runs of one version, worst pass rate first."""
    found = [
        UnstableCase(runs[0]["label"], case, passed, len(runs))
        for runs in versions
        if len(runs) > 1
        for case, passed in _pass_counts(runs).items()
        if 0 < passed < len(runs)
    ]
    return sorted(found, key=lambda u: (u.version, u.passed / u.runs, u.case))


def _pass_counts(runs: list[dict[str, Any]]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for run in runs:
        for record in run["cases"]:
            counts[record["id"]] = counts.get(record["id"], 0) + bool(record["passed"])
    return counts
