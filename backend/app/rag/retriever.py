from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from app.llm.base import EmbeddingModel
from app.rag.chunker import chunk_documents
from app.rag.evidence import tokenize
from app.rag.loader import Document
from app.rag.store import ScoredChunk, VectorStore

_BATCH_SIZE = 32


@dataclass(frozen=True)
class Hit:
    chunk_id: str
    doc_id: str
    source: str
    title: str
    heading: str
    text: str
    score: float

    def as_dict(self) -> dict[str, Any]:
        return {
            "doc_id": self.doc_id,
            "title": self.title,
            "source": self.source,
            "heading": self.heading,
            "snippet": self.text,
            "score": round(self.score, 4),
        }

    @classmethod
    def from_scored(cls, scored: ScoredChunk) -> "Hit":
        chunk = scored.chunk
        return cls(
            chunk_id=chunk.chunk_id,
            doc_id=chunk.doc_id,
            source=chunk.source,
            title=chunk.title,
            heading=chunk.heading,
            text=chunk.text,
            score=scored.score,
        )


@dataclass(frozen=True)
class IndexStats:
    documents: int
    chunks: int
    dimension: int


class Retriever:
    def __init__(self, store: VectorStore, embeddings: EmbeddingModel) -> None:
        self.store = store
        self.embeddings = embeddings

    def index(self, documents: list[Document], *, max_chars: int = 700) -> IndexStats:
        chunks = chunk_documents(documents, max_chars=max_chars)
        vectors: list[list[float]] = []
        for start in range(0, len(chunks), _BATCH_SIZE):
            batch = chunks[start : start + _BATCH_SIZE]
            vectors.extend(self.embeddings.embed([chunk.text for chunk in batch]))

        self.store.reset()
        if chunks:
            self.store.add(chunks, vectors)

        dimension = len(vectors[0]) if vectors else getattr(self.embeddings, "dimension", 0)
        return IndexStats(documents=len(documents), chunks=len(chunks), dimension=dimension)

    def search(self, query: str, top_k: int = 5, *, require_overlap: bool = False) -> list[Hit]:
        if self.store.count() == 0:
            raise ValueError("index is empty; run `python -m app.cli index` first")
        vector = self.embeddings.embed([query])[0]
        scored = self.store.search(vector, top_k * 4 if require_overlap else top_k)
        if require_overlap:
            query_tokens = set(tokenize(query))
            scored = [
                item for item in scored if query_tokens & set(tokenize(item.chunk.text))
            ][:top_k]
        return [Hit.from_scored(item) for item in scored]
