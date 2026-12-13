from __future__ import annotations

import math
import sqlite3
from array import array
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

from app.rag.chunker import Chunk

_SCHEMA = """
CREATE TABLE IF NOT EXISTS chunks (
    chunk_id TEXT PRIMARY KEY,
    doc_id TEXT NOT NULL,
    source TEXT NOT NULL,
    title TEXT NOT NULL,
    heading TEXT NOT NULL,
    text TEXT NOT NULL,
    start_line INTEGER NOT NULL,
    vector BLOB NOT NULL
);
CREATE INDEX IF NOT EXISTS chunks_by_doc ON chunks (doc_id);
"""


def normalize(vector: Sequence[float]) -> list[float]:
    norm = math.sqrt(sum(value * value for value in vector))
    if norm == 0.0:
        return list(vector)
    return [value / norm for value in vector]


def _pack(vector: Sequence[float]) -> bytes:
    return array("f", vector).tobytes()


def _unpack(blob: bytes) -> list[float]:
    values = array("f")
    values.frombytes(blob)
    return list(values)


@dataclass(frozen=True)
class ScoredChunk:
    chunk: Chunk
    score: float


class VectorStore:
    def __init__(self, path: Path | str) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._connection = sqlite3.connect(self.path)
        self._connection.executescript(_SCHEMA)
        self._connection.commit()

    def reset(self) -> None:
        self._connection.execute("DELETE FROM chunks")
        self._connection.commit()

    def add(self, chunks: list[Chunk], vectors: list[list[float]]) -> None:
        if len(chunks) != len(vectors):
            raise ValueError(f"expected {len(chunks)} vectors, received {len(vectors)}")
        rows = [
            (
                chunk.chunk_id,
                chunk.doc_id,
                chunk.source,
                chunk.title,
                chunk.heading,
                chunk.text,
                chunk.start_line,
                _pack(normalize(vector)),
            )
            for chunk, vector in zip(chunks, vectors)
        ]
        self._connection.executemany(
            "INSERT OR REPLACE INTO chunks "
            "(chunk_id, doc_id, source, title, heading, text, start_line, vector) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            rows,
        )
        self._connection.commit()

    def count(self) -> int:
        return int(self._connection.execute("SELECT COUNT(*) FROM chunks").fetchone()[0])

    def all_chunks(self) -> list[Chunk]:
        rows = self._connection.execute(
            "SELECT chunk_id, doc_id, source, title, heading, text, start_line FROM chunks"
        ).fetchall()
        return [
            Chunk(
                chunk_id=row[0],
                doc_id=row[1],
                source=row[2],
                title=row[3],
                heading=row[4],
                text=row[5],
                start_line=row[6],
            )
            for row in rows
        ]

    def vector_width(self) -> int:
        row = self._connection.execute("SELECT vector FROM chunks LIMIT 1").fetchone()
        if row is None:
            return 0
        return len(row[0]) // 4

    def search(self, vector: Sequence[float], top_k: int = 5) -> list[ScoredChunk]:
        query = normalize(vector)
        rows = self._connection.execute(
            "SELECT chunk_id, doc_id, source, title, heading, text, start_line, vector "
            "FROM chunks"
        ).fetchall()

        scored: list[ScoredChunk] = []
        for chunk_id, doc_id, source, title, heading, text, start_line, blob in rows:
            stored = _unpack(blob)
            if len(stored) != len(query):
                raise ValueError(
                    f"embedding dimension mismatch: index has {len(stored)}, "
                    f"query has {len(query)}; rebuild the index after changing models"
                )
            score = sum(left * right for left, right in zip(query, stored))
            scored.append(
                ScoredChunk(
                    chunk=Chunk(
                        chunk_id=chunk_id,
                        doc_id=doc_id,
                        source=source,
                        title=title,
                        heading=heading,
                        text=text,
                        start_line=start_line,
                    ),
                    score=score,
                )
            )

        scored.sort(key=lambda item: item.score, reverse=True)
        return scored[:top_k]

    def close(self) -> None:
        self._connection.close()

    def __enter__(self) -> "VectorStore":
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()
