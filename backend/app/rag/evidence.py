from __future__ import annotations

import re
from typing import Protocol, Sequence

_ASCII = re.compile(r"[0-9a-z_]+")
_CJK = re.compile(r"[\u4e00-\u9fff]+")
_STOPWORDS = frozenset(
    {
        "a", "about", "all", "also", "an", "and", "any", "are", "as", "at",
        "be", "but", "by", "can", "do", "does", "down", "for", "from", "get",
        "got", "how", "i", "if", "in", "into", "is", "it", "its", "just",
        "made", "make", "more", "most", "my", "need", "no", "not", "of", "on",
        "one", "only", "or", "out", "over", "own", "per", "same", "so", "some",
        "such", "than", "that", "the", "then", "there", "these", "they",
        "this", "those", "to", "too", "two", "under", "up", "use", "used",
        "using", "very", "want", "was", "what", "when", "where", "which",
        "why", "with", "you",
    }
)


def tokenize(text: str) -> list[str]:
    lowered = text.lower()
    tokens = [token for token in _ASCII.findall(lowered) if token not in _STOPWORDS]
    for run in _CJK.findall(lowered):
        tokens.extend(run)
        tokens.extend(run[index : index + 2] for index in range(len(run) - 1))
    return tokens


class Scored(Protocol):
    score: float


def has_evidence(hits: Sequence[Scored], *, min_score: float) -> bool:
    return bool(hits) and hits[0].score >= min_score
