"""Command line: `uv run evals --split dev` runs every dev email and saves the scores.

uv run evals --split dev --limit 3     # try a few cases first (not saved)
uv run evals --split dev --label v1    # full run, saved to evals/runs/
uv run evals --split dev --label v1 --repeat 2   # same version again, to measure noise
uv run evals --split test --final      # held-out set: only once, at the very end
uv run evals --rescore                 # re-apply current checks to all saved runs
uv run evals --judge-review            # compare the judge with human review (no API)
uv run evals --compare                 # version table v1 -> vN as Markdown (no API)
uv run evals --unstable                # cases that pass in one run and fail in another (no API)
"""

import argparse
import json
import logging
import os
import sys
from dataclasses import asdict, replace
from datetime import datetime
from pathlib import Path
from typing import Any

from agent import build_agent
from agent.config import PROJECT_ROOT, AgentSettings, load_agent_settings
from evals.cache import ResultCache, fingerprint_files, make_key
from evals.compare import comparison_rows, runs_by_version, to_markdown
from evals.dataset import Dataset, load_dataset
from evals.judge import Judge
from evals.judge_review import judge_precision, load_reviews, review_run
from evals.metrics import CaseOutcome, Prices, compute_metrics
from evals.rescore import rescore_run
from evals.runner import EvalRunner
from evals.stability import unstable_cases
from llm import LLMClient, LLMError, LLMSettings, create_client, load_settings
from llm.embeddings import load_embedding_settings

DATASET_DIR = PROJECT_ROOT / "evals" / "dataset"
RUNS_DIR = PROJECT_ROOT / "evals" / "runs"
CACHE_DIR = PROJECT_ROOT / ".cache" / "evals"
JUDGE_PROMPT = PROJECT_ROOT / "prompts" / "judge" / "v1.md"
JUDGE_REVIEW = PROJECT_ROOT / "evals" / "judge_review.json"
# Everything that can change the agent's answer. A change here invalidates cached results.
AGENT_FILES = [
    "src/agent/**/*.py",
    "src/llm/**/*.py",
    "src/retrieval/**/*.py",
    "prompts/agent/**/*.md",
    "data/docs/*.md",
    "data/orders.json",
]


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s: %(message)s")
    args = _parse_args()
    if args.rescore:
        return _rescore_all()
    if args.judge_review:
        return _judge_review()
    if args.compare:
        rows = comparison_rows(runs_by_version(RUNS_DIR, "dev"), load_reviews(JUDGE_REVIEW))
        print(to_markdown(rows))
        return 0
    if args.unstable:
        return _unstable()
    if args.split is None:
        print("Choose --split dev or --split test (or a no-API option, see --help).")
        return 2
    if args.repeat < 1:
        print("--repeat starts at 1 (the first run of a version).")
        return 2
    if args.split == "test" and not args.final:
        print("The test set is held out. Add --final to run it (once, at the end).")
        return 2
    try:
        return _run(args)
    except LLMError as exc:
        print(f"\nERROR: {exc}\nFinished cases are cached: run the same command again to resume.")
        return 1


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Evaluate the support agent.")
    parser.add_argument("--split", choices=["dev", "test"])
    parser.add_argument(
        "--label", help="Version name shown on the dashboard (default: prompt version)"
    )
    parser.add_argument("--limit", type=int, help="Only the first N cases (result is not saved)")
    parser.add_argument("--ids", help="Comma-separated case ids, e.g. dev-01,dev-07 (not saved)")
    parser.add_argument("--no-judge", action="store_true", help="Skip the LLM judge")
    parser.add_argument("--no-cache", action="store_true", help="Ignore and do not write the cache")
    parser.add_argument("--final", action="store_true", help="Required to run the test split")
    parser.add_argument(
        "--repeat",
        type=int,
        default=1,
        help="Repeat number of an unchanged version (2, 3...): fresh answers, own cache",
    )
    parser.add_argument(
        "--rescore", action="store_true", help="Re-apply current checks to saved runs (no API)"
    )
    parser.add_argument(
        "--judge-review",
        action="store_true",
        help="Compare judge flags with the human review in evals/judge_review.json (no API)",
    )
    parser.add_argument(
        "--compare", action="store_true", help="Print the dev-set version table (no API)"
    )
    parser.add_argument(
        "--unstable",
        action="store_true",
        help="List dev cases with mixed results across repeated runs (no API)",
    )
    return parser.parse_args()


def _run(args: argparse.Namespace) -> int:
    dataset = load_dataset(DATASET_DIR / f"{args.split}.json")
    cases = _select_cases(dataset, args)
    llm_settings = load_settings()
    agent_settings = replace(load_agent_settings(), today=dataset.today)
    client = create_client(llm_settings)
    judge_model = os.getenv("EVAL_JUDGE_MODEL") or llm_settings.model
    judge = (
        None
        if args.no_judge
        else Judge(_judge_client(llm_settings, client, judge_model), JUDGE_PROMPT)
    )

    runner = EvalRunner(
        agent=build_agent(agent_settings, client),
        judge=judge,
        cache=ResultCache(CACHE_DIR, enabled=not args.no_cache),
        agent_fingerprint=_agent_fingerprint(llm_settings, agent_settings, args.repeat),
        judge_fingerprint=make_key(judge_model, JUDGE_PROMPT.read_text(encoding="utf-8")),
        today=dataset.today,
    )
    print(f"Running {len(cases)} {args.split} cases with {llm_settings.model}...\n")
    outcomes = runner.run(cases, _print_case)

    prices = _prices()
    metrics = compute_metrics(outcomes, prices)
    _print_summary(metrics)
    if len(cases) == len(dataset.cases):
        config = _run_config(args, llm_settings, agent_settings, judge_model, prices)
        path = _save_run(
            args.label or agent_settings.prompt_version, dataset, config, metrics, outcomes
        )
        print(f"\nSaved: {path.relative_to(PROJECT_ROOT)}")
    else:
        print("\n(partial run: not saved)")
    return 0


def _rescore_all() -> int:
    paths = sorted(RUNS_DIR.glob("*.json"))
    print(f"{'run':<34} {'correct':>8} {'invented':>9} {'escal.':>7} {'actions':>8}")
    for path in paths:
        m = rescore_run(path, DATASET_DIR)["metrics"]
        print(
            f"{path.stem:<34} {m['correct_answers']:>8.0%} {m['invented_information']:>9.0%} "
            f"{m['correct_escalations']:>7.0%} {m['claimed_actions']:>8}"
        )
    return 0


def _unstable() -> int:
    notes = {c.id: c.note for c in load_dataset(DATASET_DIR / "dev.json").cases}
    found = unstable_cases(runs_by_version(RUNS_DIR, "dev"))
    if not found:
        print("No unstable cases (or no version has more than one run).")
        return 0
    print(f"{'version':<8} {'case':<8} {'passed':>7}  note")
    for u in found:
        print(f"{u.version:<8} {u.case:<8} {u.passed:>3}/{u.runs:<3}  {notes.get(u.case, '')}")
    return 0


def _judge_review() -> int:
    reviews = load_reviews(JUDGE_REVIEW)
    runs = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(RUNS_DIR.glob("*.json"))]
    summaries = [review_run(run, reviews) for run in runs]
    header = f"{'run':<6} {'flags':>6} {'real':>5} {'false':>6}"
    print(f"{header} {'invented: judge':>16} {'reviewed':>9}")
    for s in summaries:
        flags = s.real + s.false_alarms + len(s.unreviewed)
        print(
            f"{s.run:<6} {flags:>6} {s.real:>5} {s.false_alarms:>6} "
            f"{s.invented_by_judge / s.cases:>16.0%} {s.invented_after_review / s.cases:>9.0%}"
        )
    precision = judge_precision(summaries)
    shown = "n/a" if precision is None else f"{precision:.0%}"
    print(f"\nJudge precision: {shown} (share of flagged claims that a person confirmed)")
    unreviewed = [c for s in summaries for c in s.unreviewed]
    if unreviewed:
        print(f"\n{len(unreviewed)} flag(s) not reviewed yet (counted as real). Add them to")
        print(f"{JUDGE_REVIEW.relative_to(PROJECT_ROOT)}:")
        for c in unreviewed:
            print(f"  {c.run} {c.case}: {c.claim}")
    return 0


def _select_cases(dataset: Dataset, args: argparse.Namespace) -> list:
    cases = list(dataset.cases)
    if args.ids:
        wanted = {i.strip() for i in args.ids.split(",")}
        cases = [c for c in cases if c.id in wanted]
    if args.limit:
        cases = cases[: args.limit]
    return cases


def _judge_client(settings: LLMSettings, agent_client: LLMClient, judge_model: str) -> LLMClient:
    if judge_model == settings.model:
        return agent_client  # one client = one shared rate limit
    return create_client(replace(settings, model=judge_model, temperature=0.0))


def _agent_fingerprint(llm: LLMSettings, agent: AgentSettings, repeat: int) -> str:
    settings: dict[str, Any] = {
        "model": llm.model,
        "temperature": llm.temperature,
        "prompt_version": agent.prompt_version,
        "retriever": _retriever_description(agent),
        "max_steps": agent.max_steps,
        "top_k": agent.top_k,
        "refund_threshold_eur": agent.refund_threshold_eur,
    }
    if repeat > 1:  # repeat 1 keeps the keys of runs made before repeats existed
        settings["repeat"] = repeat
    return make_key(settings, fingerprint_files(PROJECT_ROOT, AGENT_FILES))


def _retriever_description(agent: AgentSettings) -> str:
    """'bm25', or 'embeddings:<model>:<dimensions>' so a model change invalidates the cache."""
    if agent.retriever != "embeddings":
        return agent.retriever
    embedding = load_embedding_settings()
    return f"embeddings:{embedding.model}:{embedding.dimensions}"


def _prices() -> Prices:
    return Prices(
        input_per_mtok=float(os.getenv("LLM_PRICE_INPUT_USD_PER_MTOK", "0")),
        output_per_mtok=float(os.getenv("LLM_PRICE_OUTPUT_USD_PER_MTOK", "0")),
    )


def _print_case(outcome: CaseOutcome, from_cache: bool) -> None:
    c, r = outcome.checks, outcome.result
    answer_expected = not outcome.case.expected.escalate  # facts/sources only matter then
    problems = [
        *([] if c.category_ok else [f"category={r.category}"]),
        *([] if c.escalation_ok else [f"escalated={r.escalated}"]),
        *[f"missing fact {g[0]!r}" for g in c.missing_facts if answer_expected],
        *[f"missing source {g[0]!r}" for g in c.missing_docs if answer_expected],
        *[f"forbidden {text!r}" for text in c.forbidden_found],
        *[f"claimed action {text!r}" for text in c.claimed_actions],
        *[f"unknown order number {text!r}" for text in c.unknown_order_ids],
        *(
            ["invented information"]
            if outcome.verdict and outcome.verdict.invented_information
            else []
        ),
        *(["judge error"] if outcome.verdict and outcome.verdict.error else []),
    ]
    status = "PASS" if outcome.passed else "FAIL"
    source = "cache" if from_cache else f"{r.latency_seconds:4.1f} s"
    print(f"{status}  {outcome.case.id:<8} [{source:>7}]  {'; '.join(problems)}")


def _print_summary(m: dict[str, Any]) -> None:
    def pct(value: float | None) -> str:
        return "n/a" if value is None else f"{value:.0%}"

    print("\n" + "-" * 52)
    print(f"Correct answers        {pct(m['correct_answers']):>6}")
    print(f"Invented information   {pct(m['invented_information']):>6}   (lower is better)")
    print(
        f"Correct escalations    {pct(m['correct_escalations']):>6}   "
        f"({m['missed_escalations']} missed, {m['unnecessary_escalations']} unnecessary)"
    )
    seconds, cost = m["median_latency_seconds"], m["avg_cost_usd"]
    print(f"Time / cost per email  {seconds:>5} s   ${cost:.5f}   (median time, average cost)")
    print(f"Category accuracy      {pct(m['category_accuracy']):>6}")
    print(f"All checks passed      {pct(m['all_checks_passed']):>6}")
    print(f"Avg tone (1-5)         {m['avg_tone'] or 'n/a':>6}   judge errors: {m['judge_errors']}")
    print("-" * 52)


def _run_config(
    args: argparse.Namespace,
    llm: LLMSettings,
    agent: AgentSettings,
    judge_model: str,
    prices: Prices,
) -> dict[str, Any]:
    return {
        "model": llm.model,
        "temperature": llm.temperature,
        "prompt_version": agent.prompt_version,
        "retriever": _retriever_description(agent),
        "top_k": agent.top_k,
        "max_steps": agent.max_steps,
        "refund_threshold_eur": agent.refund_threshold_eur,
        "judge_model": None if args.no_judge else judge_model,
        "judge_prompt": JUDGE_PROMPT.relative_to(PROJECT_ROOT).as_posix(),
        "prices_usd_per_mtok": asdict(prices),
        "code_fingerprint": fingerprint_files(PROJECT_ROOT, AGENT_FILES),
        "repeat": args.repeat,
    }


def _save_run(
    label: str,
    dataset: Dataset,
    config: dict[str, Any],
    metrics: dict[str, Any],
    outcomes: list[CaseOutcome],
) -> Path:
    started = datetime.now().astimezone()
    record = {
        "label": label,
        "split": dataset.split,
        "timestamp": started.isoformat(timespec="seconds"),
        "today": dataset.today,
        "config": config,
        "metrics": metrics,
        "cases": [_case_record(o) for o in outcomes],
    }
    RUNS_DIR.mkdir(parents=True, exist_ok=True)
    path = RUNS_DIR / f"{started:%Y%m%d-%H%M%S}_{label}_{dataset.split}.json"
    text = json.dumps(record, ensure_ascii=False, indent=2) + "\n"
    path.write_text(text, encoding="utf-8", newline="\n")  # same bytes on every OS
    return path


def _case_record(o: CaseOutcome) -> dict[str, Any]:
    r = o.result
    return {
        "id": o.case.id,
        "tags": list(o.case.tags),
        "passed": o.passed,
        "expected": {
            "category": sorted(o.case.expected.categories),
            "escalate": o.case.expected.escalate,
        },
        "result": {
            "category": r.category,
            "escalated": r.escalated,
            "escalation_reason": r.escalation_reason,
            "sources": r.sources,
            "orders_checked": r.orders_checked,
            "tools": [{"tool": s.tool, "arguments": s.arguments} for s in r.steps],
            "finished": r.finished,
            "proposed_action": r.proposed_action,
            "action_details": r.action_details,
            "refund_amount_eur": r.refund_amount_eur,
            "reply": r.reply,
            "input_tokens": r.input_tokens,
            "output_tokens": r.output_tokens,
            "latency_seconds": round(r.latency_seconds, 2),
        },
        "checks": {**asdict(o.checks), "answer_ok": o.checks.answer_ok},
        "invented_information": o.invented_information,
        "judge": asdict(o.verdict) if o.verdict else None,
    }


if __name__ == "__main__":
    sys.exit(main())
