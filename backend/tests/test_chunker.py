from __future__ import annotations

import unittest

from app.rag.chunker import chunk_document, chunk_documents
from app.rag.loader import Document

DOC = Document(
    doc_id="demo",
    source="demo.md",
    title="Demo",
    text=(
        "# Demo\n\n"
        "Intro paragraph before any section.\n\n"
        "## Install\n\n"
        "Run the installer.\n\n"
        "Then restart the process.\n\n"
        "## Errors\n\n"
        "A failure here means the key was not exported.\n"
    ),
)


class ChunkDocumentTest(unittest.TestCase):
    def test_sections_become_separate_chunks(self) -> None:
        headings = [chunk.heading for chunk in chunk_document(DOC)]
        self.assertIn("Install", headings)
        self.assertIn("Errors", headings)

    def test_heading_is_prefixed_into_chunk_text(self) -> None:
        chunk = next(chunk for chunk in chunk_document(DOC) if chunk.heading == "Install")
        self.assertTrue(chunk.text.startswith("Install\n\n"))
        self.assertIn("Run the installer", chunk.text)

    def test_chunk_ids_are_unique(self) -> None:
        chunks = chunk_document(DOC)
        self.assertEqual(len(chunks), len({chunk.chunk_id for chunk in chunks}))

    def test_metadata_is_carried_over(self) -> None:
        chunk = chunk_document(DOC)[0]
        self.assertEqual(chunk.doc_id, "demo")
        self.assertEqual(chunk.source, "demo.md")
        self.assertEqual(chunk.title, "Demo")
        self.assertGreaterEqual(chunk.start_line, 1)

    def test_long_paragraph_is_split_under_the_budget(self) -> None:
        long_text = "word " * 400
        document = Document(
            doc_id="long",
            source="long.md",
            title="Long",
            text=f"# Long\n\n## Body\n\n{long_text}\n",
        )
        chunks = chunk_document(document, max_chars=200)
        self.assertGreater(len(chunks), 1)
        for chunk in chunks:
            body = chunk.text.split("\n\n", 1)[1] if chunk.heading else chunk.text
            self.assertLessEqual(len(body), 200)

    def test_empty_document_produces_no_chunks(self) -> None:
        document = Document(doc_id="empty", source="empty.md", title="Empty", text="   ")
        self.assertEqual(chunk_document(document), [])

    def test_chunk_documents_concatenates(self) -> None:
        other = Document(
            doc_id="other",
            source="other.md",
            title="Other",
            text="# Other\n\n## Section\n\nSome text.\n",
        )
        chunks = chunk_documents([DOC, other])
        self.assertEqual(len(chunks), len(chunk_document(DOC)) + len(chunk_document(other)))


if __name__ == "__main__":
    unittest.main()
