from __future__ import annotations

import math
import re
import zlib
from dataclasses import dataclass
from typing import Sequence

_SPLIT = re.compile(r"[^0-9a-z_]+")
_STOPWORDS = frozenset(
    {
        "a", "an", "and", "are", "as", "at", "be", "by", "can", "do", "does",
        "for", "from", "how", "i", "if", "in", "is", "it", "my", "of", "on",
        "or", "that", "the", "this", "to", "was", "what", "when", "where",
        "which", "why", "with", "you",
    }
)


def tokenize(text: str) -> list[str]:
    return [
        token
        for token in _SPLIT.split(text.lower())
        if token and token not in _STOPWORDS
    ]


def _bucket(token: str, dimension: int) -> int:
    return zlib.crc32(token.encode("utf-8")) % dimension


@dataclass
class HashingEmbeddings:
    dimension: int = 256

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        return [self._embed_one(text) for text in texts]

    def _embed_one(self, text: str) -> list[float]:
        vector = [0.0] * self.dimension
        for token in tokenize(text):
            vector[_bucket(token, self.dimension)] += 1.0
        norm = math.sqrt(sum(value * value for value in vector))
        if norm == 0.0:
            return vector
        return [value / norm for value in vector]


@dataclass
class ScriptedChat:
    replies: list[dict]

    def complete(self, messages, tools=None):
        if not self.replies:
            raise AssertionError("scripted chat ran out of replies")
        return self.replies.pop(0)
