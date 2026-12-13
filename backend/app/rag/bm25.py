from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass

from app.core.text import tokenize
from app.rag.chunker import Chunk
from app.rag.store import ScoredChunk

_K1 = 1.5
_B = 0.75


@dataclass
class Bm25Index:
    chunks: list[Chunk]
    term_counts: list[Counter]
    lengths: list[int]
    idf: dict[str, float]
    average_length: float
    max_idf: float

    @classmethod
    def build(cls, chunks: list[Chunk]) -> "Bm25Index":
        term_counts = [Counter(tokenize(chunk.text)) for chunk in chunks]
        lengths = [sum(counts.values()) for counts in term_counts]
        document_frequency: Counter = Counter()
        for counts in term_counts:
            document_frequency.update(counts.keys())

        total = len(chunks)
        idf = {
            term: math.log(1.0 + (total - freq + 0.5) / (freq + 0.5))
            for term, freq in document_frequency.items()
        }
        average = sum(lengths) / total if total else 0.0
        max_idf = max(idf.values()) if idf else 1.0
        return cls(chunks, term_counts, lengths, idf, average, max_idf)

    def search(self, query: str, top_k: int = 5) -> list[ScoredChunk]:
        terms = tokenize(query)
        if not terms or not self.chunks:
            return []

        unique_terms = set(terms)
        weights = {term: self.idf.get(term, self.max_idf) for term in unique_terms}
        total_weight = sum(weights.values()) or 1.0

        ranked: list[tuple[float, float, int]] = []
        for index, counts in enumerate(self.term_counts):
            length = self.lengths[index] or 1
            norm = _K1 * (1.0 - _B + _B * length / (self.average_length or 1.0))
            raw = 0.0
            matched = 0.0
            for term in unique_terms:
                frequency = counts.get(term, 0)
                if not frequency:
                    continue
                raw += self.idf.get(term, self.max_idf) * (frequency * (_K1 + 1.0)) / (frequency + norm)
                matched += weights[term]
            if raw > 0.0:
                ranked.append((raw, matched / total_weight, index))

        ranked.sort(key=lambda item: (item[1], item[0]), reverse=True)
        return [
            ScoredChunk(chunk=self.chunks[index], score=coverage)
            for _raw, coverage, index in ranked[:top_k]
        ]
