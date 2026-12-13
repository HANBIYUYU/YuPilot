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
    """A configured embedding endpoint wins; otherwise fall back to local hashing.

    Chat and embeddings are separate decisions: a provider like DeepSeek offers
    chat only, so the index stays lexical while answers come from a real model.
    """
    cfg = config or settings
    if offline or not cfg.embedding_configured():
        return HashingEmbeddings()
    return EmbeddingClient(
        cfg.embedding_base_url,
        cfg.embedding_api_key,
        cfg.embedding_model_name,
        cfg.embedding_dimension,
    )


def is_lexical(model: EmbeddingModel) -> bool:
    return isinstance(model, HashingEmbeddings)
