from __future__ import annotations

import contextlib
import io
import shutil
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest import mock

from app.cli import main
from app.core.config import Settings
from app.core.copy import t

DOCKER = (
    "# Docker\n\n## Missing key\n\n"
    "The container exits with MODEL_API_KEY missing when the env file is not passed.\n"
)


def work_directory() -> Path:
    path = Path(tempfile.gettempdir()) / f"yupilot-cli-{uuid.uuid4().hex}"
    path.mkdir(parents=True)
    return path


class CliTest(unittest.TestCase):
    def setUp(self) -> None:
        self.root = work_directory()
        self.corpus = self.root / "corpus"
        self.corpus.mkdir()
        (self.corpus / "docker.md").write_text(DOCKER, encoding="utf-8")
        self.db = self.root / "index.db"

    def tearDown(self) -> None:
        shutil.rmtree(self.root, ignore_errors=True)

    def run_cli(self, *args: str) -> tuple[int, str]:
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = main(list(args))
        return code, buffer.getvalue()

    def build_index(self) -> None:
        code, _ = self.run_cli(
            "index", "--corpus", str(self.corpus), "--db", str(self.db), "--offline"
        )
        self.assertEqual(code, 0)

    def test_index_reports_document_and_chunk_counts(self) -> None:
        code, output = self.run_cli(
            "index", "--corpus", str(self.corpus), "--db", str(self.db), "--offline"
        )
        self.assertEqual(code, 0)
        self.assertIn(t("cli.indexSummary", documents=1, chunks=2, dimension=256).split("/")[-1].strip(), output)

    def test_search_prints_the_matching_source(self) -> None:
        self.build_index()
        code, output = self.run_cli(
            "search", "MODEL_API_KEY missing", "--db", str(self.db), "--offline"
        )
        self.assertEqual(code, 0)
        self.assertIn("docker.md", output)

    def test_search_without_index_reports_an_error(self) -> None:
        code, output = self.run_cli("search", "anything", "--db", str(self.db), "--offline")
        self.assertEqual(code, 1)
        self.assertIn("index is empty", output)

    def test_index_on_empty_corpus_returns_one(self) -> None:
        empty = self.root / "empty"
        empty.mkdir()
        code, output = self.run_cli(
            "index", "--corpus", str(empty), "--db", str(self.db), "--offline"
        )
        self.assertEqual(code, 1)
        self.assertIn(t("cli.noDocuments", dir=empty), output)

    def test_ask_without_a_model_returns_three(self) -> None:
        self.build_index()
        with mock.patch("app.llm.provider.settings", Settings()):
            code, output = self.run_cli(
                "ask", "MODEL_API_KEY missing", "--db", str(self.db),
                "--offline", "--min-score", "0.0",
            )
        self.assertEqual(code, 3)
        self.assertIn("not configured", output)


if __name__ == "__main__":
    unittest.main()
