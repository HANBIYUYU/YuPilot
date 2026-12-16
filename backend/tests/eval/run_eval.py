from __future__ import annotations

import argparse
import json
from datetime import datetime
from pathlib import Path
from typing import Any

from app.llm.provider import build_embeddings
from app.rag.loader import load_documents
from app.rag.retriever import Retriever
from app.rag.store import VectorStore

_BACKEND = Path(__file__).resolve().parents[1]
DEFAULT_CORPUS = _BACKEND / "corpus"
DEFAULT_QUESTIONS = _BACKEND / "eval" / "questions.json"
DEFAULT_INDEX = Path(".index") / "eval.db"


def grade(
    items: list[dict[str, Any]],
    retriever: Retriever,
    top_k: int,
    *,
    require_overlap: bool,
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for item in items:
        expected = set(item.get("expected") or [])
        if not expected:
            rows.append({"item": item, "rank": None, "skipped": True})
            continue
        hits = retriever.search(item["question"], top_k, require_overlap=require_overlap)
        rank = next(
            (index + 1 for index, hit in enumerate(hits) if hit.doc_id in expected),
            None,
        )
        top = hits[0].doc_id if hits else ""
        rows.append({"item": item, "rank": rank, "skipped": False, "top": top})
    return rows


def summarize(rows: list[dict[str, Any]]) -> dict[str, float]:
    graded = [row for row in rows if not row["skipped"]]
    hits = [row for row in graded if row["rank"]]
    total = len(graded)
    return {
        "graded": total,
        "hits": len(hits),
        "abstain": len(rows) - total,
        "recall": len(hits) / total if total else 0.0,
        "mrr": sum(1.0 / row["rank"] for row in hits) / total if total else 0.0,
    }


def render_report(
    summary: dict[str, float],
    stats: Any,
    rows: list[dict[str, Any]],
    mode: str,
    top_k: int,
) -> str:
    lines = [
        "# Retrieval evaluation",
        "",
        f"- run at: {datetime.now().isoformat(timespec='seconds')}",
        f"- mode: {mode}",
        f"- corpus: {stats.documents} documents, {stats.chunks} chunks, width {stats.dimension}",
        f"- questions: {summary['graded']} graded, {summary['abstain']:.0f} abstain",
        "",
        f"| metric | value |",
        f"|---|---|",
        f"| Recall@{top_k} | {summary['recall']:.3f} |",
        f"| MRR | {summary['mrr']:.3f} |",
        "",
        "## Per question",
        "",
        "| id | rank | question |",
        "|---|---|---|",
    ]
    for row in rows:
        item = row["item"]
        rank = f"@{row['rank']}" if row["rank"] else ("abstain" if row["skipped"] else "miss")
        lines.append(f"| {item['id']} | {rank} | {item['question']} |")
    lines.append("")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--questions", default=str(DEFAULT_QUESTIONS))
    parser.add_argument("--corpus", default=str(DEFAULT_CORPUS))
    parser.add_argument("--db", default=str(DEFAULT_INDEX))
    parser.add_argument("--top-k", type=int, default=5)
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--report", default="")
    args = parser.parse_args(argv)

    items = json.loads(Path(args.questions).read_text(encoding="utf-8"))["questions"]
    documents = load_documents(args.corpus)

    with VectorStore(args.db) as store:
        retriever = Retriever(store, build_embeddings(offline=args.offline))
        stats = retriever.index(documents)
        rows = grade(items, retriever, args.top_k, require_overlap=args.offline)
        summary = summarize(rows)

    mode = "offline hashing embeddings" if args.offline else "api embeddings"
    print(f"corpus: {stats.documents} documents, {stats.chunks} chunks, width {stats.dimension}")
    print(f"mode:   {mode}")
    print()
    for row in rows:
        item = row["item"]
        if row["skipped"]:
            print(f"  skip  {item['id']:<4} {item['question']}")
            continue
        mark = "hit  " if row["rank"] else "MISS "
        rank = f"@{row['rank']}" if row["rank"] else f"top={row.get('top', '')}"
        print(f"  {mark} {item['id']:<4} {rank:<16} {item['question']}")
    print()
    print(f"Recall@{args.top_k} = {summary['recall']:.3f}    MRR = {summary['mrr']:.3f}")
    if args.offline:
        print("offline mode measures lexical overlap only; it is a floor, not the real number")

    if args.report:
        Path(args.report).write_text(
            render_report(summary, stats, rows, mode, args.top_k),
            encoding="utf-8",
        )
        print(f"report written to {args.report}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
