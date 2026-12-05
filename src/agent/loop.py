"""The agent loop: ask the model, run the tools it asks for, repeat until it submits a reply.

email ─► model ─► tool call? ─yes─► run tool ─► add result to history ─┐
            ▲                                                          │
            └──────────────────────────────────────────────────────────┘
         submit_reply ─► done        too many steps ─► escalate to a human
"""

import time

from agent.models import AgentResult, Category, CustomerEmail, ProposedAction, ToolStep
from agent.orders import OrderRepository
from agent.prompts import PromptSet
from agent.tools import ALL_TOOLS, Toolbox
from llm import LLMClient, Message, ToolResultMessage, UserMessage
from retrieval import Retriever

# Used only when the model does not finish; safe because a human takes over.
FALLBACK_REPLY = (
    "Guten Tag,\n\nvielen Dank für Ihre Nachricht. Wir haben Ihr Anliegen an eine Kollegin "
    "bzw. einen Kollegen weitergeleitet, die oder der sich so schnell wie möglich bei Ihnen "
    "meldet.\n\nViele Grüße\nIhr Kundenservice von Lindenhain Kaffee"
)


class SupportAgent:
    def __init__(
        self,
        client: LLMClient,
        retriever: Retriever,
        orders: OrderRepository,
        prompts: PromptSet,
        *,
        max_steps: int,
        top_k: int,
        refund_threshold_eur: float,
        today: str,
    ) -> None:
        self._client = client
        self._retriever = retriever
        self._orders = orders
        self._prompts = prompts
        self._max_steps = max_steps
        self._top_k = top_k
        self._refund_threshold_eur = refund_threshold_eur
        self._system_prompt = prompts.system_prompt(refund_threshold_eur)
        self._today = today

    def run(self, email: CustomerEmail) -> AgentResult:
        toolbox = Toolbox(
            self._retriever,
            self._orders,
            email.sender,
            self._top_k,
            self._today,
            self._refund_threshold_eur,
        )
        history: list[Message] = [UserMessage(self._prompts.user_prompt(email, self._today))]
        steps: list[ToolStep] = []
        tokens_in = tokens_out = 0
        # Model time + tool time only: pauses for rate limits and retries are not the agent's speed.
        busy_seconds = 0.0
        model = ""

        for _ in range(self._max_steps):
            response = self._client.chat(
                history, ALL_TOOLS, self._system_prompt, require_tool_call=True
            )
            tokens_in += response.input_tokens
            tokens_out += response.output_tokens
            busy_seconds += response.latency_seconds
            model = response.model
            history.append(response.message)

            for call in response.message.tool_calls:
                tool_started = time.perf_counter()
                result = toolbox.execute(call)
                busy_seconds += time.perf_counter() - tool_started
                steps.append(ToolStep(call.name, call.arguments, result))
                history.append(ToolResultMessage(call, result))

            if toolbox.submission is not None:
                break

        submission = toolbox.submission
        escalation_reason = toolbox.escalation_reason
        if submission is None:
            escalation_reason = f"Agent did not finish within {self._max_steps} steps."

        return AgentResult(
            category=submission.category if submission else Category.OTHER,
            reply=submission.reply if submission else FALLBACK_REPLY,
            sources=submission.sources if submission else [],
            proposed_action=submission.proposed_action if submission else ProposedAction.NONE,
            action_details=submission.action_details if submission else "",
            refund_amount_eur=submission.refund_amount_eur if submission else 0.0,
            orders_checked=toolbox.orders_checked,
            escalated=escalation_reason is not None,
            escalation_reason=escalation_reason,
            finished=submission is not None,
            steps=steps,
            model=model,
            prompt_version=self._prompts.version,
            input_tokens=tokens_in,
            output_tokens=tokens_out,
            latency_seconds=busy_seconds,
        )
