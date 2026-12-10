from __future__ import annotations

from typing import Any

from app.tools.registry import ToolDefinition, ToolRegistry

_retriever = None


def configure(retriever) -> None:
    global _retriever
    _retriever = retriever


_CORPUS: list[dict[str, Any]] = [
    {
        "doc_id": "yupilot-getting-started",
        "title": "Getting started",
        "source": "docs/getting-started.md",
        "text": (
            "Install the CLI, run `yupilot init` in an empty directory, then "
            "`yupilot dev` to start the local server on port 8000. The first "
            "run creates a local SQLite database."
        ),
    },
    {
        "doc_id": "yupilot-auth-token",
        "title": "Authentication token expired",
        "source": "docs/auth.md",
        "text": (
            "A 401 response with error `token_expired` means the API token "
            "lifetime (24h) has elapsed. Refresh it with `yupilot auth "
            "refresh`, or set YUPILOT_TOKEN to a long-lived token in CI."
        ),
    },
    {
        "doc_id": "yupilot-deploy-docker",
        "title": "Deploying with Docker",
        "source": "docs/deploy.md",
        "text": (
            "Build with `docker build -t yupilot .` and run with `docker run "
            "-p 8000:8000 --env-file .env yupilot`. The image exposes 8000 and "
            "expects MODEL_API_KEY at runtime, never baked into the image."
        ),
    },
    {
        "doc_id": "yupilot-webhook-timeout",
        "title": "Webhook delivery timeouts",
        "source": "docs/webhooks.md",
        "text": (
            "Webhook deliveries time out after 10 seconds and are retried "
            "five times with exponential backoff. Handlers must return 2xx "
            "within 10s or acknowledge and process asynchronously."
        ),
    },
]


def _score(query: str, text: str) -> int:
    tokens = {token for token in query.lower().replace("?", " ").split() if len(token) > 2}
    haystack = text.lower()
    return sum(1 for token in tokens if token in haystack)


def _search(query: str, top_k: int) -> list[dict[str, Any]]:
    scored = [
        {
            "doc_id": doc["doc_id"],
            "title": doc["title"],
            "source": doc["source"],
            "snippet": doc["text"],
            "score": _score(query, doc["title"] + " " + doc["text"]),
        }
        for doc in _CORPUS
    ]
    scored.sort(key=lambda row: row["score"], reverse=True)
    return [row for row in scored[:top_k] if row["score"] > 0]


def search_knowledge(query: str, top_k: int = 3) -> dict[str, Any]:
    if _retriever is not None:
        hits = _retriever.search(query, top_k)
        return {"query": query, "results": [hit.as_dict() for hit in hits], "result_count": len(hits)}
    results = _search(query, top_k)
    return {"query": query, "results": results, "result_count": len(results)}


SEARCH_KNOWLEDGE_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "query": {
            "type": "string",
            "minLength": 1,
            "description": "Search terms describing the user's problem. Prefer keywords over a full sentence.",
        },
        "top_k": {
            "type": "integer",
            "minimum": 1,
            "maximum": 10,
            "default": 3,
            "description": "How many documents to return (1-10).",
        },
    },
    "required": ["query"],
    "additionalProperties": False,
}


def register(registry: ToolRegistry) -> None:
    registry.register(
        ToolDefinition(
            name="search_knowledge",
            description=(
                "Search the product documentation for passages relevant to the "
                "user's problem. Returns ranked snippets with source ids."
            ),
            parameters=SEARCH_KNOWLEDGE_SCHEMA,
            handler=search_knowledge,
        )
    )
