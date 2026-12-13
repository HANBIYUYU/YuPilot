from __future__ import annotations

from typing import Any

from app.core.copy import t
from app.rag.loader import load_documents
from app.rag.retriever import Retriever
from app.tools.registry import ToolDefinition, ToolRegistry

SEARCH_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "query": {
            "type": "string",
            "minLength": 1,
            "description": "检索关键词。可以是人物名、地点名或情节片段，中文即可。",
        },
        "top_k": {
            "type": "integer",
            "minimum": 1,
            "maximum": 10,
            "default": 4,
            "description": "返回几条，默认 5。",
        },
    },
    "required": ["query"],
    "additionalProperties": False,
}

FIND_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "keyword": {
            "type": "string",
            "minLength": 1,
            "description": "标题或路径里的关键词，用来定位是哪一篇。",
        }
    },
    "required": ["keyword"],
    "additionalProperties": False,
}

READ_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "doc_id": {
            "type": "string",
            "minLength": 1,
            "description": "find_document 返回的 doc_id，例如 '02 正文/第一章/1-1 醒来'。",
        },
        "max_chars": {
            "type": "integer",
            "minimum": 200,
            "maximum": 8000,
            "default": 3000,
            "description": "最多返回多少字符。",
        },
    },
    "required": ["doc_id"],
    "additionalProperties": False,
}


def build_session_registry(
    retriever: Retriever,
    sink: list[dict[str, Any]],
    *,
    lexical: bool,
    corpus_root: Any,
) -> ToolRegistry:
    registry = ToolRegistry()
    documents_cache: list[Any] = []

    def documents() -> list[Any]:
        if not documents_cache:
            documents_cache.extend(load_documents(corpus_root))
        return documents_cache

    seen: set[str] = set()

    def search_knowledge(query: str, top_k: int = 4) -> dict[str, Any]:
        hits = retriever.search(query, top_k * 2, require_overlap=lexical)
        results = []
        for hit in hits:
            if hit.chunk_id in seen:
                continue
            seen.add(hit.chunk_id)
            if len(results) >= top_k:
                continue
            sink.append(
                {
                    "chunk_id": hit.chunk_id,
                    "title": hit.title,
                    "heading": hit.heading,
                    "source": hit.source,
                    "snippet": " ".join(hit.text.split())[:400],
                    "score": round(hit.score, 4),
                }
            )
            results.append(
                {
                    "ref": f"S{len(sink)}",
                    "title": hit.title,
                    "heading": hit.heading,
                    "snippet": " ".join(hit.text.split())[:220],
                }
            )
        if not results:
            return {"count": 0, "note": t("tools.noNewResults")}
        return {"count": len(results), "results": results}

    def find_document(keyword: str) -> dict[str, Any]:
        needle = keyword.strip().lower()
        matches = [
            {"doc_id": document.doc_id, "title": document.title, "source": document.source}
            for document in documents()
            if needle in document.doc_id.lower() or needle in document.title.lower()
        ]
        return {"count": len(matches), "documents": matches[:10]}

    def read_document(doc_id: str, max_chars: int = 3000) -> dict[str, Any]:
        for document in documents():
            if document.doc_id == doc_id or document.source == doc_id:
                return {
                    "doc_id": document.doc_id,
                    "title": document.title,
                    "truncated": len(document.text) > max_chars,
                    "text": document.text[:max_chars],
                }
        return {"found": False, "hint": t("tools.readNotFound")}

    registry.register(
        ToolDefinition(
            name="search_knowledge",
            description=t("tools.searchDescription"),
            parameters=SEARCH_SCHEMA,
            handler=search_knowledge,
        )
    )
    registry.register(
        ToolDefinition(
            name="find_document",
            description=t("tools.findDescription"),
            parameters=FIND_SCHEMA,
            handler=find_document,
        )
    )
    registry.register(
        ToolDefinition(
            name="read_document",
            description=t("tools.readDescription"),
            parameters=READ_SCHEMA,
            handler=read_document,
        )
    )
    return registry
