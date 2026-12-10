from __future__ import annotations

from app.core.config import Settings, settings
from app.llm.base import ChatModel, EmbeddingModel, LLMError
from app.llm.fake import HashingEmbeddings
from app.llm.openai_compat import ChatClient, EmbeddingClient


def build_chat(config: Settings | None = None) -> ChatModel:
    cfg = config or settings
    if not cfg.chat_configured():
        raise LLMError(
            "chat model is not configured: set MODEL_BASE_URL, MODEL_API_KEY and MODEL_NAME"
        )
    return ChatClient(cfg.model_base_url, cfg.model_api_key, cfg.model_name)


def build_embeddings(config: Settings | None = None, *, offline: bool = False) -> EmbeddingModel:
    if offline:
        return HashingEmbeddings()
    cfg = config or settings
    if not cfg.embedding_configured():
        raise LLMError(
            "embedding model is not configured: set EMBEDDING_BASE_URL, "
            "EMBEDDING_API_KEY and EMBEDDING_MODEL_NAME, or use --offline"
        )
    return EmbeddingClient(
        cfg.embedding_base_url,
        cfg.embedding_api_key,
        cfg.embedding_model_name,
        cfg.embedding_dimension,
    )
