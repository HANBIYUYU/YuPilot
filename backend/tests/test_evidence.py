from __future__ import annotations

import unittest
from dataclasses import dataclass

from app.rag.evidence import has_evidence, tokenize


@dataclass
class FakeHit:
    score: float


class TokenizeTest(unittest.TestCase):
    def test_keeps_technical_tokens_and_drops_stopwords(self) -> None:
        tokens = tokenize("How do I fix MODEL_API_KEY missing in docker?")
        self.assertIn("model_api_key", tokens)
        self.assertIn("docker", tokens)
        self.assertNotIn("the", tokens)

    def test_chinese_characters_become_unigrams_and_bigrams(self) -> None:
        tokens = tokenize("重试几次")
        self.assertIn("重", tokens)
        self.assertIn("重试", tokens)
        self.assertIn("几次", tokens)


class HasEvidenceTest(unittest.TestCase):
    def test_no_hits_is_no_evidence(self) -> None:
        self.assertFalse(has_evidence([], min_score=0.15))

    def test_score_below_threshold_is_no_evidence(self) -> None:
        self.assertFalse(has_evidence([FakeHit(0.05)], min_score=0.15))

    def test_score_at_threshold_is_evidence(self) -> None:
        self.assertTrue(has_evidence([FakeHit(0.15)], min_score=0.15))


if __name__ == "__main__":
    unittest.main()
