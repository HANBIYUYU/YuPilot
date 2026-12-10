from __future__ import annotations

from typing import Any, Protocol, Sequence


class LLMError(Exception):
    def __init__(self, message: str, *, status: int | None = None, body: str = "") -> None:
        self.status = status
        self.body = body
        super().__init__(message)


class ChatModel(Protocol):
    def complete(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]: ...


class EmbeddingModel(Protocol):
    dimension: int

    def embed(self, texts: Sequence[str]) -> list[list[float]]: ...
