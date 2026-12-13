from __future__ import annotations

import shutil
import tempfile
import unittest
import uuid
from pathlib import Path

from app.llm.fake import HashingEmbeddings
from app.rag.loader import load_documents
from app.rag.retriever import Retriever
from app.rag.store import VectorStore

DOCKER = (
    "# Docker\n\n## Missing key\n\n"
    "The container exits with MODEL_API_KEY missing when the env file is not passed.\n"
)
AUTH = (
    "# Auth\n\n## Token expiry\n\n"
    "A 401 token_expired means the token lifetime of 24 hours has elapsed.\n"
)


def work_directory() -> Path:
    path = Path(tempfile.gettempdir()) / f"yupilot-test-{uuid.uuid4().hex}"
    path.mkdir(parents=True)
    return path


class RetrieverTest(unittest.TestCase):
    def setUp(self) -> None:
        self.root = work_directory()
        self.corpus = self.root / "corpus"
        self.corpus.mkdir()
        (self.corpus / "docker.md").write_text(DOCKER, encoding="utf-8")
        (self.corpus / "auth.md").write_text(AUTH, encoding="utf-8")
        self.documents = load_documents(self.corpus)
        self.db = self.root / "index.db"

    def tearDown(self) -> None:
        shutil.rmtree(self.root, ignore_errors=True)

    def test_load_documents_reads_markdown_and_skips_other_files(self) -> None:
        (self.corpus / "notes.txt").write_text("extra", encoding="utf-8")
        (self.corpus / "image.png").write_bytes(b"\x89PNG")
        sources = {document.source for document in load_documents(self.corpus)}
        self.assertEqual(sources, {"docker.md", "auth.md", "notes.txt"})

    def test_index_reports_counts_and_width(self) -> None:
        with VectorStore(self.db) as store:
            stats = Retriever(store, HashingEmbeddings()).index(self.documents)
        self.assertEqual(stats.documents, 2)
        self.assertGreaterEqual(stats.chunks, 2)
        self.assertEqual(stats.dimension, 256)

    def test_search_returns_the_matching_document_first(self) -> None:
        with VectorStore(self.db) as store:
            retriever = Retriever(store, HashingEmbeddings())
            retriever.index(self.documents)
            hits = retriever.search("MODEL_API_KEY missing env file", 3)
        self.assertTrue(hits)
        self.assertEqual(hits[0].doc_id, "docker")
        self.assertGreater(hits[0].score, 0.0)

    def test_index_is_rebuilt_not_appended(self) -> None:
        with VectorStore(self.db) as store:
            retriever = Retriever(store, HashingEmbeddings())
            first = retriever.index(self.documents)
            second = retriever.index(self.documents)
            stored = store.count()
        self.assertEqual(first.chunks, second.chunks)
        self.assertEqual(stored, second.chunks)

    def test_search_on_empty_index_raises(self) -> None:
        with VectorStore(self.db) as store:
            with self.assertRaises(ValueError):
                Retriever(store, HashingEmbeddings()).search("anything")

    def test_dimension_mismatch_is_reported(self) -> None:
        with VectorStore(self.db) as store:
            Retriever(store, HashingEmbeddings()).index(self.documents)
            with self.assertRaises(ValueError) as ctx:
                store.search([0.1] * 8, 1)
        self.assertIn("dimension mismatch", str(ctx.exception))

    def test_overlap_filter_drops_chunks_without_shared_tokens(self) -> None:
        with VectorStore(self.db) as store:
            retriever = Retriever(store, HashingEmbeddings())
            retriever.index(self.documents)
            hits = retriever.search("zzz qqq", 3, require_overlap=True)
        self.assertEqual(hits, [])

    def test_overlap_filter_keeps_the_matching_document(self) -> None:
        with VectorStore(self.db) as store:
            retriever = Retriever(store, HashingEmbeddings())
            retriever.index(self.documents)
            hits = retriever.search("MODEL_API_KEY missing", 3, require_overlap=True)
        self.assertTrue(hits)
        self.assertEqual(hits[0].doc_id, "docker")

    def test_missing_corpus_directory_raises(self) -> None:
        with self.assertRaises(FileNotFoundError):
            load_documents(self.root / "nope")


if __name__ == "__main__":
    unittest.main()
