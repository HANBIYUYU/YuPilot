from __future__ import annotations

import re
from dataclasses import dataclass

from app.rag.loader import Document

_HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*$")
_WIKILINK = re.compile(r"\[\[([^\]|]+)(?:\|([^\]]+))?\]\]")



def _plain(text: str) -> str:
    return _WIKILINK.sub(lambda match: (match.group(2) or match.group(1)).strip(), text)


@dataclass(frozen=True)
class Chunk:
    chunk_id: str
    doc_id: str
    source: str
    title: str
    heading: str
    text: str
    start_line: int


def _sections(document: Document) -> list[tuple[str, list[tuple[int, str]]]]:
    sections: list[tuple[str, list[tuple[int, str]]]] = []
    heading = ""
    paragraphs: list[tuple[int, str]] = []
    current: list[str] = []
    current_start = 1

    def close_paragraph() -> None:
        nonlocal current
        text = "\n".join(current).strip()
        if text:
            paragraphs.append((current_start, text))
        current = []

    for number, line in enumerate(document.text.splitlines(), start=1):
        match = _HEADING.match(line)
        if match and len(match.group(1)) >= 2:
            close_paragraph()
            if paragraphs:
                sections.append((heading, paragraphs))
            heading = match.group(2).strip()
            paragraphs = []
            continue
        if not line.strip():
            close_paragraph()
            continue
        if not current:
            current_start = number
        current.append(line)

    close_paragraph()
    if paragraphs:
        sections.append((heading, paragraphs))
    return sections


def _split_long(paragraph: str, max_chars: int) -> list[str]:
    if len(paragraph) <= max_chars:
        return [paragraph]

    pieces: list[str] = []
    remaining = paragraph
    while len(remaining) > max_chars:
        cut = remaining.rfind("\n", 0, max_chars)
        if cut <= 0:
            cut = remaining.rfind(" ", 0, max_chars)
        if cut <= 0:
            cut = max_chars
        pieces.append(remaining[:cut].strip())
        remaining = remaining[cut:].strip()
    if remaining:
        pieces.append(remaining)
    return [piece for piece in pieces if piece]


def _pack(
    paragraphs: list[tuple[int, str]],
    max_chars: int,
) -> list[tuple[int, list[str]]]:
    windows: list[tuple[int, list[str]]] = []
    current: list[str] = []
    current_length = 0
    current_start = paragraphs[0][0] if paragraphs else 1

    for line_number, paragraph in paragraphs:
        for piece in _split_long(paragraph, max_chars):
            if current and current_length + len(piece) + 2 > max_chars:
                windows.append((current_start, current))
                current = []
                current_length = 0
            if not current:
                current_start = line_number
            current.append(piece)
            current_length += len(piece) + 2

    if current:
        windows.append((current_start, current))
    return windows


def chunk_document(
    document: Document,
    *,
    max_chars: int = 700,
    min_chars: int | None = None,
) -> list[Chunk]:
    floor = 0 if min_chars is None else min_chars
    chunks: list[Chunk] = []
    for heading, paragraphs in _sections(document):
        for start_line, window in _pack(paragraphs, max_chars):
            body = _plain("\n\n".join(window))
            if body.strip() == f"# {document.title}":
                continue
            if len(body.strip()) < floor:
                continue
            text = f"{heading}\n\n{body}" if heading else body
            chunks.append(
                Chunk(
                    chunk_id=f"{document.doc_id}#{len(chunks):03d}",
                    doc_id=document.doc_id,
                    source=document.source,
                    title=document.title,
                    heading=heading,
                    text=text,
                    start_line=start_line,
                )
            )
    return chunks


def chunk_documents(
    documents: list[Document],
    *,
    max_chars: int = 700,
    min_chars: int | None = None,
) -> list[Chunk]:
    floor = 0 if min_chars is None else min_chars
    chunks: list[Chunk] = []
    for document in documents:
        chunks.extend(chunk_document(document, max_chars=max_chars, min_chars=floor))
    return chunks
