from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from app.agent.prompts import system_prompt, user_prompt
from app.core.config import Settings
from app.core.copy import t
from app.core.paths import corpus_dir
from app.llm.base import LLMError
from app.llm.provider import build_chat, build_embeddings, is_lexical
from app.rag.evidence import has_evidence
from app.rag.loader import load_documents
from app.rag.retriever import Retriever
from app.rag.store import VectorStore

_BACKEND = Path(__file__).resolve().parents[1]
DEFAULT_CORPUS = corpus_dir()
DEFAULT_INDEX = Path(".index") / "index.db"


def _allow_inference() -> bool:
    return os.getenv("ALLOW_INFERENCE", "1").strip().lower() in {"1", "true", "yes", "on"}


def _min_chars() -> int:
    return int(os.getenv("CHUNK_MIN_CHARS", "0") or 0)


def _snippet(text: str, limit: int = 160) -> str:
    collapsed = " ".join(text.split())
    return collapsed[:limit] + ("..." if len(collapsed) > limit else "")


def command_index(args: argparse.Namespace) -> int:
    documents = load_documents(args.corpus)
    if not documents:
        print(t("cli.noDocuments", dir=args.corpus))
        return 1

    embeddings = build_embeddings(offline=args.offline)
    with VectorStore(args.db) as store:
        stats = Retriever(store, embeddings).index(documents, min_chars=_min_chars())

    print(t("cli.indexSummary", documents=stats.documents, chunks=stats.chunks, dimension=stats.dimension))
    print(t("cli.indexPath", path=Path(args.db)))
    return 0


def command_search(args: argparse.Namespace) -> int:
    embeddings = build_embeddings(offline=args.offline)
    with VectorStore(args.db) as store:
        hits = Retriever(store, embeddings).search(
            args.query, args.top_k, require_overlap=is_lexical(embeddings)
        )

    if not hits:
        print(t("cli.noMatches"))
        return 2

    for rank, hit in enumerate(hits, start=1):
        print(t("cli.searchLine", rank=rank, score=f"{hit.score:.4f}", source=hit.source, heading=hit.heading or "-"))
        print("   " + _snippet(hit.text))
    return 0


def command_ask(args: argparse.Namespace) -> int:
    embeddings = build_embeddings(offline=args.offline)
    lexical = is_lexical(embeddings)
    with VectorStore(args.db) as store:
        hits = Retriever(store, embeddings).search(
            args.query, args.top_k, require_overlap=lexical
        )

    threshold = args.min_score if args.min_score is not None else (0.15 if lexical else 0.05)
    if not has_evidence(hits, min_score=threshold):
        print(t("cli.insufficient", score=f"{(hits[0].score if hits else 0):.4f}", threshold=f"{threshold:.2f}"))
        for hit in hits:
            print("   - " + t("cli.sourceLine", number="-", source=hit.source, heading=hit.heading or "-", score=f"{hit.score:.4f}"))
        return 2

    chat = build_chat()
    reply = chat.complete(
        [
            {"role": "system", "content": system_prompt(allow_inference=_allow_inference())},
            {"role": "user", "content": user_prompt(args.query, hits)},
        ]
    )
    answer = (reply.get("content") or "").strip()
    if not answer:
        print(t("cli.emptyAnswer"))
        return 2

    print(answer)
    if args.show_sources:
        print("\n" + t("cli.sourcesHeader"))
        for number, hit in enumerate(hits, start=1):
            print(t("cli.sourceLine", number=number, source=hit.source, heading=hit.heading or "-", score=f"{hit.score:.4f}"))
    return 0


def command_doctor(args: argparse.Namespace) -> int:
    config = Settings.from_env()
    problems = 0

    print(f"chat model configured:      {config.chat_configured()}")
    print(f"embedding model configured: {config.embedding_configured()}")
    if not config.chat_configured():
        problems += 1
    if not config.embedding_configured() and not args.offline:
        problems += 1

    if args.offline:
        print("embedding mode:             offline (hashing), index must be built with --offline")
    else:
        print(f"embedding model:            {config.embedding_model_name or '(unset)'}")

    index_path = Path(args.db)
    print(f"index present:              {index_path.exists()}")
    if not index_path.exists():
        return 1 if problems else 0

    with VectorStore(index_path) as store:
        count = store.count()
        width = store.vector_width()

    print(f"indexed chunks:             {count}")
    print(f"configured width:           {config.embedding_dimension or '(unset)'}")
    print(f"index width:                {width or '(empty)'}")
    if config.embedding_configured() and config.embedding_dimension and width and width != config.embedding_dimension:
        print("dimension mismatch: rebuild the index with the current embedding model")
        problems += 1
    return 1 if problems else 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="yupilot", description="Agentic technical support")
    subparsers = parser.add_subparsers(dest="command", required=True)

    def add_common(sub: argparse.ArgumentParser) -> None:
        sub.add_argument("--corpus", default=str(DEFAULT_CORPUS))
        sub.add_argument("--db", default=str(DEFAULT_INDEX))
        sub.add_argument("--offline", action="store_true",
                         help="use deterministic hashing embeddings instead of an API")

    index = subparsers.add_parser("index", help="build the index from the corpus")
    add_common(index)
    index.set_defaults(handler=command_index)

    search = subparsers.add_parser("search", help="retrieve passages without a model")
    add_common(search)
    search.add_argument("query")
    search.add_argument("--top-k", type=int, default=8)
    search.set_defaults(handler=command_search)

    ask = subparsers.add_parser("ask", help="answer a question with citations")
    add_common(ask)
    ask.add_argument("query")
    ask.add_argument("--top-k", type=int, default=8)
    ask.add_argument("--min-score", type=float, default=None)
    ask.add_argument("--show-sources", action="store_true")
    ask.set_defaults(handler=command_ask)

    doctor = subparsers.add_parser("doctor", help="check configuration and index")
    doctor.add_argument("--db", default=str(DEFAULT_INDEX))
    doctor.add_argument("--offline", action="store_true")
    doctor.set_defaults(handler=command_doctor)

    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return int(args.handler(args))
    except LLMError as exc:
        print(t("cli.error", detail=exc))
        if exc.body:
            print(exc.body)
        return 3
    except (FileNotFoundError, ValueError) as exc:
        print(t("cli.error", detail=exc))
        return 1


if __name__ == "__main__":
    sys.exit(main())
