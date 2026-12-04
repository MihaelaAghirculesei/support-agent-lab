"""Customer support agent: tool-calling loop over company documents and orders."""

from agent.config import AgentSettings, load_agent_settings
from agent.loop import SupportAgent
from agent.models import AgentResult, Category, CustomerEmail
from agent.orders import OrderRepository
from agent.prompts import PromptSet
from llm import LLMClient, create_client, load_settings
from retrieval import BM25Retriever, load_chunks


def build_agent(
    settings: AgentSettings | None = None, client: LLMClient | None = None
) -> SupportAgent:
    """Wires everything together from the .env configuration."""
    settings = settings or load_agent_settings()
    return SupportAgent(
        client=client or create_client(load_settings()),
        retriever=BM25Retriever(load_chunks(settings.docs_dir)),
        orders=OrderRepository.from_file(settings.orders_path),
        prompts=PromptSet.load(settings.prompts_dir, settings.prompt_version),
        max_steps=settings.max_steps,
        top_k=settings.top_k,
        refund_threshold_eur=settings.refund_threshold_eur,
        today=settings.today,
    )


__all__ = ["AgentResult", "Category", "CustomerEmail", "SupportAgent", "build_agent"]
