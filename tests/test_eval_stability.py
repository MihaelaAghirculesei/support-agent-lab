from typing import Any

from evals.stability import UnstableCase, unstable_cases


def _run(label: str, passed: dict[str, bool]) -> dict[str, Any]:
    return {"label": label, "cases": [{"id": i, "passed": p} for i, p in passed.items()]}


def test_only_cases_with_mixed_results_are_unstable() -> None:
    runs = [
        _run("v5", {"dev-01": True, "dev-02": True, "dev-03": False}),
        _run("v5", {"dev-01": True, "dev-02": False, "dev-03": False}),
        _run("v5", {"dev-01": True, "dev-02": False, "dev-03": False}),
    ]

    assert unstable_cases([runs]) == [UnstableCase("v5", "dev-02", passed=1, runs=3)]


def test_versions_with_a_single_run_are_skipped() -> None:
    assert unstable_cases([[_run("v1", {"dev-01": True})]]) == []


def test_worst_pass_rate_comes_first_within_a_version() -> None:
    runs = [
        _run("v6", {"dev-01": True, "dev-02": True}),
        _run("v6", {"dev-01": True, "dev-02": False}),
        _run("v6", {"dev-01": False, "dev-02": False}),
    ]

    assert [u.case for u in unstable_cases([runs])] == ["dev-02", "dev-01"]
