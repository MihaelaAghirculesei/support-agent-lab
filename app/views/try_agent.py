"""Try page: write a customer email (or pick an example) and see what the agent does with it."""

import json
import re
from datetime import date

import streamlit as st

from agent import AgentResult, CustomerEmail, ProposedAction, SupportAgent, build_agent
from agent.config import PROJECT_ROOT, load_agent_settings
from agent.run_log import append_run
from evals.metrics import Prices
from llm import LLMError
from retrieval import Chunk, load_chunks

EXAMPLES_DIR = PROJECT_ROOT / "examples" / "emails"
FIELDS = ("sender", "subject", "body")

CATEGORY_LABELS = {
    "question": "Question",
    "order": "Order",
    "return": "Return",
    "complaint": "Complaint",
    "other": "Other",
}
ACTION_LABELS = {
    ProposedAction.CANCEL_ORDER: "Cancel the order",
    ProposedAction.CHANGE_ORDER: "Change the order",
    ProposedAction.SEND_RETURN_LABEL: "Send a return label",
    ProposedAction.SEND_REPLACEMENT: "Send a replacement",
    ProposedAction.REFUND: "Refund",
    ProposedAction.PARCEL_INVESTIGATION: "Open a parcel investigation",
    ProposedAction.REPAIR: "Arrange a repair",
    ProposedAction.OTHER: "Other action",
}


@st.cache_resource(show_spinner=False)
def _agent() -> SupportAgent:
    return build_agent()


@st.cache_data(show_spinner=False)
def _answer(sender: str, subject: str, body: str) -> dict[str, object]:
    """The same email gets the stored answer again: no second request to the free tier."""
    email = CustomerEmail(sender, subject, body)
    result = _agent().run(email)
    append_run("app", email, result)
    return result.to_dict()


@st.cache_data(show_spinner=False)
def _examples() -> dict[str, dict[str, str]]:
    examples = {}
    for path in sorted(EXAMPLES_DIR.glob("*.json")):
        email = json.loads(path.read_text(encoding="utf-8"))
        examples[email["subject"]] = email
    return examples


@st.cache_data(show_spinner=False)
def _sections() -> dict[str, Chunk]:
    return {chunk.source_id: chunk for chunk in load_chunks(load_agent_settings().docs_dir)}


def main() -> None:
    st.title("Try the agent")
    st.caption(
        "*Lindenhain Kaffee* is a **fictional** German online coffee shop. Write a customer "
        "email in German, or start from an example, and see how the agent handles it."
        + _demo_date_note()
    )
    form_column, result_column = st.columns([2, 3], gap="large")
    with form_column:
        email = _email_form()
    with result_column:
        if email is not None:
            _run_agent(email)
        if "result" in st.session_state:
            _show_result(AgentResult.from_dict(st.session_state["result"]))
        else:
            st.info("The reply, the documents the agent used and its decision appear here.")


def _demo_date_note() -> str:
    """Replies say "vor 2 Tagen": the reader needs the agent's date to check them."""
    today = date.fromisoformat(load_agent_settings().today)
    if today == date.today():
        return ""
    return (
        f" The demo is set on **{today:%d.%m.%Y}**, the day the fictional orders are built around."
    )


def _email_form() -> CustomerEmail | None:
    """Returns the email when the button is pressed, otherwise None."""
    examples = _examples()
    st.selectbox(
        "Start from an example",
        list(examples),
        index=None,
        placeholder="Choose an example email",
        key="example",
        on_change=_fill_example,
        args=(examples,),
    )
    with st.form("email"):
        st.text_input("From", key="sender", placeholder="kunde@example.com")
        st.text_input("Subject", key="subject")
        st.text_area("Message", key="body", height=220)
        pressed = st.form_submit_button("Answer email", type="primary", width="stretch")
    if not pressed:
        return None
    sender, subject, body = (st.session_state[field].strip() for field in FIELDS)
    if not body:
        st.warning("Please write a message first.")
        return None
    return CustomerEmail(sender or "unbekannt@example.com", subject, body)


def _fill_example(examples: dict[str, dict[str, str]]) -> None:
    chosen = st.session_state["example"]
    if chosen is not None:
        for field in FIELDS:
            st.session_state[field] = examples[chosen][field]


def _run_agent(email: CustomerEmail) -> None:
    with st.spinner("The agent is reading the email and searching the shop documents..."):
        try:
            st.session_state["result"] = _answer(email.sender, email.subject, email.body)
        except LLMError as exc:
            st.session_state.pop("result", None)
            st.error(f"The model could not answer. {exc}", icon=":material/error:")


def _show_result(result: AgentResult) -> None:
    if result.escalated:
        st.warning(
            f"**Handed to a person.** {_plain_text(result.escalation_reason or '')}",
            icon=":material/support_agent:",
        )
    else:
        st.success("**Answered by the agent.** No person needed.", icon=":material/check_circle:")

    category, time, cost = st.columns(3)
    category.metric("Category", CATEGORY_LABELS.get(result.category, result.category))
    time.metric("Time", f"{result.latency_seconds:.1f} s")
    cost.metric(
        "Cost",
        f"${Prices.from_env().cost(result.input_tokens, result.output_tokens):.4f}",
        help="At paid list prices. On the free tier used here it costs nothing.",
    )
    if _has_own_action(result):
        _show_proposed_action(result)

    st.subheader("Reply")
    with st.container(border=True):
        st.markdown(_plain_text(result.reply))

    st.subheader("Sources")
    _show_sources(result)
    with st.expander("How the agent worked"):
        _show_steps(result)


def _has_own_action(result: AgentResult) -> bool:
    """An escalated case with action "other" only repeats the hand-over: not shown twice."""
    if result.proposed_action is ProposedAction.NONE:
        return False
    return not (result.escalated and result.proposed_action is ProposedAction.OTHER)


def _show_proposed_action(result: AgentResult) -> None:
    amount = f" ({result.refund_amount_eur:.2f} €)" if result.refund_amount_eur else ""
    action = ACTION_LABELS.get(result.proposed_action, result.proposed_action)
    st.info(
        f"**Proposed for a person to approve:** {action}{amount}. "
        f"{_plain_text(result.action_details)}",
        icon=":material/approval:",
    )


def _show_sources(result: AgentResult) -> None:
    if not result.sources:
        st.caption("No document cited.")
    sections = _sections()
    for source_id in result.sources:
        chunk = sections.get(source_id)
        if chunk is None:
            st.markdown(f"- `{source_id}` (not a known section)")
            continue
        with st.expander(f"{chunk.doc_title}: {chunk.section}"):
            st.markdown(chunk.text)
            st.caption(f"data/docs/{chunk.doc_id}.md")
    if result.orders_checked:
        st.caption(f"Orders looked up: {', '.join(result.orders_checked)}")


def _show_steps(result: AgentResult) -> None:
    for number, step in enumerate(result.steps, start=1):
        arguments = json.dumps(step.arguments, ensure_ascii=False)
        st.markdown(f"**{number}. {step.tool}**")
        st.code(arguments, language="json", wrap_lines=True)
    st.caption(
        f"Model {result.model}, prompt {result.prompt_version}, "
        f"{result.input_tokens} tokens in, {result.output_tokens} out."
    )


def _plain_text(text: str) -> str:
    """Shows model text as written: characters with a meaning in Markdown are escaped
    ($ would start a formula), and single line breaks are kept."""
    escaped = re.sub(r"([\\`*_\[\]<>#|~$])", r"\\\1", text)
    return escaped.replace("\n", "  \n")


main()
