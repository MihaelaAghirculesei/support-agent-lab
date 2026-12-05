"""Shared test doubles: a scripted model and tiny in-memory data."""

from llm import AssistantMessage, ChatResponse, Message, ToolCall, ToolSpec
from retrieval import Chunk, SearchHit

ORDER = {
    "order_id": "LK-10002",
    "customer_email": "lukas.schneider@example.com",
    "status": "Versendet",
    "tracking_number": "TRK-LK10002",
    "order_date": "2026-12-01",
    "shipped_date": "2026-12-02",
    "delivered_date": None,
}
CHUNK = Chunk("versand", "Versand", "Sendungsverfolgung", "Sie erhalten eine Sendungsnummer.")


class FakeRetriever:
    def search(self, query: str, top_k: int) -> list[SearchHit]:
        return [SearchHit(CHUNK, 1.0)]


class ScriptedClient:
    """Plays back one list of tool calls per model turn, and records what it was sent."""

    def __init__(self, *turns: list[ToolCall]) -> None:
        self._turns = list(turns)
        self.requests: list[list[Message]] = []

    def chat(
        self,
        messages: list[Message],
        tools: list[ToolSpec],
        system_prompt: str | None = None,
        require_tool_call: bool = False,
    ) -> ChatResponse:
        self.requests.append(list(messages))
        calls = self._turns.pop(0) if self._turns else [ToolCall("search_docs", {"query": "x"})]
        return ChatResponse(AssistantMessage(tool_calls=tuple(calls)), "fake-model", 100, 20, 0.5)


def submit(category: str = "order", sources: list[str] | None = None) -> ToolCall:
    reply = {"category": category, "reply": "Guten Tag ...", "sources": sources or []}
    return ToolCall("submit_reply", reply)
