from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

_SUFFIXES = {".md", ".markdown", ".txt"}


@dataclass(frozen=True)
class Document:
    doc_id: str
    source: str
    title: str
    text: str


def _title_of(text: str, fallback: str) -> str:
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("# "):
            return stripped[2:].strip()
    return fallback


def load_documents(root: Path | str) -> list[Document]:
    root_path = Path(root)
    if not root_path.is_dir():
        raise FileNotFoundError(f"corpus directory not found: {root_path}")

    documents: list[Document] = []
    for path in sorted(root_path.rglob("*")):
        if not path.is_file():
            continue
        if path.suffix.lower() not in _SUFFIXES:
            continue
        if any(part.startswith(".") for part in path.relative_to(root_path).parts):
            continue
        text = path.read_text(encoding="utf-8").strip()
        if not text:
            continue
        source = path.relative_to(root_path).as_posix()
        documents.append(
            Document(
                doc_id=source.rsplit(".", 1)[0],
                source=source,
                title=_title_of(text, path.stem),
                text=text,
            )
        )
    return documents
