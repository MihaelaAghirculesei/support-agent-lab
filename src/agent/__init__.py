"""Customer support agent: tool-calling loop over company documents and orders."""

from agent.config import AgentSettings, load_agent_settings
from agent.loop import SupportAgent
from agent.models import AgentResult, Category, CustomerEmail, ProposedAction
from agent.orders import OrderRepository
from agent.prompts import PromptSet
from llm import LLMClient, create_client, load_settings
from llm.embeddings import create_embedder, load_embedding_settings
from retrieval import BM25Retriever, EmbeddingRetriever, Retriever, VectorCache, load_chunks


def build_agent(
    settings: AgentSettings | None = None, client: LLMClient | None = None
) -> SupportAgent:
    """Wires everything together from the .env configuration."""
    settings = settings or load_agent_settings()
    return SupportAgent(
        client=client or create_client(load_settings()),
        retriever=build_retriever(settings),
        orders=OrderRepository.from_file(settings.orders_path),
        prompts=PromptSet.load(settings.prompts_dir, settings.prompt_version),
        max_steps=settings.max_steps,
        top_k=settings.top_k,
        refund_threshold_eur=settings.refund_threshold_eur,
        today=settings.today,
    )


def build_retriever(settings: AgentSettings) -> Retriever:
    chunks = load_chunks(settings.docs_dir)
    if settings.retriever == "bm25":
        return BM25Retriever(chunks)
    embedding = load_embedding_settings()
    cache = VectorCache(settings.vector_cache_dir, embedding.model, embedding.dimensions)
    return EmbeddingRetriever(chunks, create_embedder(load_settings(), embedding), cache)


__all__ = [
    "AgentResult",
    "Category",
    "CustomerEmail",
    "ProposedAction",
    "SupportAgent",
    "build_agent",
]
