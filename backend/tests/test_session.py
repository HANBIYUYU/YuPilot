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
from app.tools.session import build_session_registry

DOCS = {
    "第一章.md": "# 第一章\n\n## 醒来\n\n夏在通风管道里醒来，林檎在旁边等他。\n",
    "人物/林檎.md": "# 林檎\n\n## 设定\n\n林檎是工坊主人，嘴硬心软，戴着管钳。\n",
    "长文.md": "# 长文\n\n## 正文\n\n" + "坍缩锚点现实常数。" * 200,
}


def work_directory() -> Path:
    path = Path(tempfile.gettempdir()) / f"yupilot-session-{uuid.uuid4().hex}"
    path.mkdir(parents=True)
    return path


class SessionRegistryTest(unittest.TestCase):
    def setUp(self) -> None:
        self.root = work_directory()
        for name, text in DOCS.items():
            target = self.root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text, encoding="utf-8")

        self.db = self.root / "index.db"
        self.sink: list[dict] = []
        self.store = VectorStore(self.db)
        self.retriever = Retriever(self.store, HashingEmbeddings())
        self.retriever.index(load_documents(self.root))
        self.registry = build_session_registry(
            self.retriever, self.sink, lexical=True, corpus_root=self.root
        )

    def tearDown(self) -> None:
        self.store.close()
        shutil.rmtree(self.root, ignore_errors=True)

    def call(self, name: str, **arguments):
        tool = self.registry.get(name)
        return tool.handler(**arguments)

    def test_search_returns_numbered_refs_and_fills_sink(self) -> None:
        result = self.call("search_knowledge", query="林檎 管钳", top_k=3)
        self.assertGreaterEqual(result["count"], 1)
        self.assertEqual(result["results"][0]["ref"], "S1")
        self.assertEqual(len(self.sink), result["count"])
        self.assertIn("snippet", self.sink[0])

    def test_search_refs_keep_increasing_across_calls(self) -> None:
        first = self.call("search_knowledge", query="林檎", top_k=2)
        second = self.call("search_knowledge", query="夏 醒来", top_k=2)
        first_refs = [item["ref"] for item in first["results"]]
        second_refs = [item["ref"] for item in second["results"]]
        self.assertEqual(first_refs[0], "S1")
        self.assertGreater(len(first_refs), 0)
        self.assertGreater(len(second_refs), 0)
        self.assertNotIn(second_refs[0], first_refs)

    def test_find_document_matches_title(self) -> None:
        result = self.call("find_document", keyword="林檎")
        self.assertEqual(result["count"], 1)
        self.assertEqual(result["documents"][0]["doc_id"], "人物/林檎")

    def test_read_document_returns_text(self) -> None:
        result = self.call("read_document", doc_id="第一章", max_chars=2000)
        self.assertIn("通风管道", result["text"])
        self.assertEqual(result["doc_id"], "第一章")

    def test_read_document_truncates(self) -> None:
        result = self.call("read_document", doc_id="长文", max_chars=200)
        self.assertLessEqual(len(result["text"]), 200)
        self.assertTrue(result["truncated"])

    def test_unknown_document_is_reported(self) -> None:
        result = self.call("read_document", doc_id="不存在")
        self.assertFalse(result["found"])


if __name__ == "__main__":
    unittest.main()
