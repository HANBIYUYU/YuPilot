from __future__ import annotations

from typing import Protocol, Sequence

from app.core.text import tokenize

__all__ = ["has_evidence", "tokenize"]


class Scored(Protocol):
    score: float


def has_evidence(hits: Sequence[Scored], *, min_score: float) -> bool:
    return bool(hits) and hits[0].score >= min_score
