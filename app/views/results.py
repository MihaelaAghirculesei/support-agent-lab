"""Results page: four headline numbers for the final version, then the story v1 -> vN.

Every number is read from the saved eval runs in evals/runs/; nothing is typed in by hand.
"""

from dataclasses import dataclass

import altair as alt
import streamlit as st

from agent.config import PROJECT_ROOT
from evals.compare import VersionStats, load_version_notes, runs_by_version, version_stats
from evals.judge_review import load_reviews

RUNS_DIR = PROJECT_ROOT / "evals" / "runs"
REVIEWS = PROJECT_ROOT / "evals" / "judge_review.json"
VERSION_NOTES = PROJECT_ROOT / "evals" / "versions.json"

ACCENT = "#257de0"  # the final version
MUTED = "#b4b4b4"  # earlier versions


@dataclass(frozen=True)
class ChartMetric:
    field: str
    axis_format: str
    note: str


CHART_METRICS = {
    "Correct answers": ChartMetric(
        "correct_answers", ".0%", "Higher is better. The line shows the lowest and highest run."
    ),
    "Invented information": ChartMetric(
        "invented_reviewed", ".0%", "Lower is better. Checked by an AI judge, then by a person."
    ),
    "Correct escalations": ChartMetric(
        "correct_escalations", ".0%", "Higher is better: the right cases go to a person."
    ),
    "Time per answer": ChartMetric("median_seconds", ".1f", "Seconds, median. Lower is better."),
}


def main() -> None:
    reviews = load_reviews(REVIEWS)
    dev_runs = runs_by_version(RUNS_DIR, "dev")
    dev = [version_stats(runs, reviews) for runs in dev_runs]
    test_runs = runs_by_version(RUNS_DIR, "test")

    st.title("How reliable is the agent?")
    if test_runs:
        final_runs = test_runs[-1]
        _headline(version_stats(final_runs, reviews), final_runs[-1]["metrics"]["cases"])
    else:
        st.info("No final test run yet: `uv run evals --split test --final`.")
    if dev:
        final_label = test_runs[-1][0]["label"] if test_runs else dev[-1].label
        cases = dev_runs[0][0]["metrics"]["cases"]
        _version_story(dev, cases, final_label, load_version_notes(VERSION_NOTES))


def _headline(final: VersionStats, cases: int) -> None:
    st.caption(
        f"Final version **{final.label}**, measured once on **{cases} test emails** "
        "that were never used to improve the agent."
    )
    correct, invented, escalations, speed = st.columns(4)
    correct.metric(
        "Correct answers",
        f"{final.correct_answers:.0%}",
        help="Emails the agent should answer itself: every key fact in the reply is right.",
        border=True,
    )
    invented.metric(
        "Invented information",
        f"{final.invented_reviewed:.0%}",
        help="Replies with a claim that is in neither the shop documents nor the order data. "
        "Flagged by an AI judge, confirmed by a person. Lower is better.",
        border=True,
    )
    escalations.metric(
        "Correct escalations",
        f"{final.correct_escalations:.0%}",
        help="Right decision to hand the case to a person or not: "
        f"{final.missed_escalations:g} missed, {final.unnecessary_escalations:g} unnecessary.",
        border=True,
    )
    speed.metric(
        "Time per answer",
        f"{final.median_seconds:.1f} s",
        help=f"Median time. Cost: ${final.cost_usd:.4f} per email at paid list prices; "
        "the free tier used here costs nothing.",
        border=True,
    )


def _version_story(
    dev: list[VersionStats], cases: int, final_label: str, notes: dict[str, str]
) -> None:
    st.subheader("Version by version")
    st.caption(
        f"Each change was measured on the same {cases} development emails. "
        "Versions run several times show their average."
    )
    choice = st.segmented_control(
        "Show", list(CHART_METRICS), default="Correct answers", label_visibility="collapsed"
    )
    metric = CHART_METRICS[choice or "Correct answers"]
    st.altair_chart(_chart(dev, metric, final_label, notes), width="stretch")
    st.caption(metric.note)

    st.dataframe(_table(dev, notes), hide_index=True, width="stretch")
    st.caption(
        "How the numbers are measured: `evals/README.md`. "
        "What still goes wrong: `docs/FAILURES.md`. Why v6 was chosen: `docs/DECISIONS.md`."
    )


def _chart(
    dev: list[VersionStats], metric: ChartMetric, final_label: str, notes: dict[str, str]
) -> alt.LayerChart:
    rows = [
        {
            "version": f"{s.label} · final" if s.label == final_label else s.label,
            "change": notes.get(s.label, ""),
            "value": getattr(s, metric.field),
            "low": s.correct_answers_min,
            "high": s.correct_answers_max,
            "runs": s.runs,
            "final": s.label == final_label,
        }
        for s in dev
    ]
    base = alt.Chart(alt.Data(values=rows)).encode(
        x=alt.X("version:N", sort=None, title=None, axis=alt.Axis(labelAngle=0))
    )
    bars = base.mark_bar(cornerRadiusTopLeft=4, cornerRadiusTopRight=4, size=44).encode(
        y=alt.Y("value:Q", title=None, axis=alt.Axis(format=metric.axis_format, tickCount=5)),
        color=alt.condition("datum.final", alt.value(ACCENT), alt.value(MUTED)),
        tooltip=[
            alt.Tooltip("version:N", title="Version"),
            alt.Tooltip("change:N", title="What changed"),
            alt.Tooltip("value:Q", title="Value", format=metric.axis_format),
            alt.Tooltip("runs:Q", title="Runs"),
        ],
    )
    if metric.field != "correct_answers":
        return alt.layer(bars).properties(height=320)
    ranges = (
        base.transform_filter("datum.runs > 1")
        .mark_rule(strokeWidth=2, color="#555555")
        .encode(y="low:Q", y2="high:Q")
    )
    return alt.layer(bars, ranges).properties(height=320)


def _table(dev: list[VersionStats], notes: dict[str, str]) -> list[dict[str, object]]:
    return [
        {
            "Version": s.label,
            "What changed": notes.get(s.label, ""),
            "Runs": s.runs,
            "Correct answers": f"{s.correct_answers:.0%}",
            "Invented information": f"{s.invented_reviewed:.0%}",
            "Correct escalations": f"{s.correct_escalations:.0%}",
            "Missed escalations": f"{round(s.missed_escalations, 1):g}",
            "Time": f"{s.median_seconds:.1f} s",
        }
        for s in dev
    ]


main()
