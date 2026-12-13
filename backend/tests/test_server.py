from __future__ import annotations

import shutil
import tempfile
import unittest
import uuid
from pathlib import Path

from app.core.config import Settings
from app.llm.fake import HashingEmbeddings
from app.rag.loader import load_documents
from app.rag.retriever import Retriever
from app.rag.store import VectorStore
from app.server import Answerer

DOCKER = (
    "# Docker\n\n## Missing key\n\n"
    "The container exits with MODEL_API_KEY missing when the env file is not passed.\n"
)


def work_directory() -> Path:
    path = Path(tempfile.gettempdir()) / f"yupilot-server-{uuid.uuid4().hex}"
    path.mkdir(parents=True)
    return path


class AnswererTest(unittest.TestCase):
    def setUp(self) -> None:
        self.root = work_directory()
        corpus = self.root / "corpus"
        corpus.mkdir()
        (corpus / "docker.md").write_text(DOCKER, encoding="utf-8")
        self.db = self.root / "index.db"
        with VectorStore(self.db) as store:
            Retriever(store, HashingEmbeddings()).index(load_documents(corpus))

    def tearDown(self) -> None:
        shutil.rmtree(self.root, ignore_errors=True)

    def test_offline_mode_returns_passages_without_a_model(self) -> None:
        result = Answerer(self.db, offline=True, config=Settings()).answer("MODEL_API_KEY missing")
        self.assertEqual(result["mode"], "retrieval")
        self.assertFalse(result["refused"])
        self.assertTrue(result["sources"])
        self.assertEqual(result["sources"][0]["source"], "docker.md")
        self.assertIn("docker", result["answer"].lower())

    def test_unrelated_question_is_refused(self) -> None:
        result = Answerer(self.db, offline=True, config=Settings()).answer("what is the weather tomorrow")
        self.assertEqual(result["mode"], "refused")
        self.assertTrue(result["refused"])

    def test_sources_carry_rank_and_score(self) -> None:
        result = Answerer(self.db, offline=True, config=Settings()).answer("MODEL_API_KEY missing")
        source = result["sources"][0]
        self.assertEqual(source["n"], 1)
        self.assertGreater(source["score"], 0.0)
        self.assertIn("snippet", source)


if __name__ == "__main__":
    unittest.main()
