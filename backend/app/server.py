from __future__ import annotations

import argparse
import json
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from app.agent.prompts import SYSTEM_PROMPT, user_prompt
from app.core.config import Settings
from app.llm.base import LLMError
from app.llm.provider import build_chat, build_embeddings
from app.rag.evidence import has_evidence
from app.rag.retriever import Hit, Retriever
from app.rag.store import VectorStore

_BACKEND = Path(__file__).resolve().parents[1]
_FRONTEND = _BACKEND.parent / "frontend"

_CONTENT_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".webmanifest": "application/manifest+json",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".ico": "image/x-icon",
}

_REFUSAL = "资料里没有能回答这个问题的内容。能补充一下报错原文或版本号吗?"


class Answerer:
    def __init__(
        self,
        db: str | Path,
        *,
        offline: bool,
        top_k: int = 5,
        min_score: float = 0.15,
    ) -> None:
        self.db = Path(db)
        self.offline = offline
        self.top_k = top_k
        self.min_score = min_score

    def answer(self, question: str) -> dict[str, Any]:
        config = Settings.from_env()
        embeddings = build_embeddings(config, offline=self.offline)
        with VectorStore(self.db) as store:
            hits = Retriever(store, embeddings).search(
                question, self.top_k, require_overlap=self.offline
            )

        sources = [_as_source(number, hit) for number, hit in enumerate(hits, start=1)]

        if not has_evidence(hits, min_score=self.min_score):
            return {"answer": _REFUSAL, "sources": sources, "mode": "refused", "refused": True}

        if self.offline or not config.chat_configured():
            return {
                "answer": _passages_only(hits),
                "sources": sources,
                "mode": "retrieval",
                "refused": False,
            }

        reply = build_chat(config).complete(
            [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt(question, hits)},
            ]
        )
        answer = (reply.get("content") or "").strip()
        if not answer:
            return {"answer": _REFUSAL, "sources": sources, "mode": "refused", "refused": True}
        return {"answer": answer, "sources": sources, "mode": "model", "refused": False}


def _as_source(number: int, hit: Hit) -> dict[str, Any]:
    return {
        "n": number,
        "title": hit.title,
        "heading": hit.heading or "body",
        "source": hit.source,
        "snippet": " ".join(hit.text.split())[:400],
        "score": round(hit.score, 4),
    }


def _passages_only(hits: list[Hit]) -> str:
    lines = ["还没接上模型，先把资料里最接近的几段原文给你："]
    for number, hit in enumerate(hits[:3], start=1):
        lines.append(f"\n[{number}] {hit.title} · {hit.heading or 'body'}")
        lines.append(" ".join(hit.text.split())[:260])
    return "\n".join(lines)


class ApiHandler(BaseHTTPRequestHandler):
    root: Path = _FRONTEND
    answerer: Answerer
    server_version = "YuPilot/0.3"

    def do_GET(self) -> None:
        path = urlparse(self.path).path
        if path == "/api/health":
            self._json({"status": "ok", "mode": "offline" if self.answerer.offline else "api"})
            return
        self._static(path)

    def do_POST(self) -> None:
        if urlparse(self.path).path != "/api/ask":
            self.send_error(HTTPStatus.NOT_FOUND)
            return

        length = int(self.headers.get("Content-Length") or 0)
        if length > 64_000:
            self.send_error(HTTPStatus.REQUEST_ENTITY_TOO_LARGE)
            return

        try:
            payload = json.loads(self.rfile.read(length) or b"{}")
        except json.JSONDecodeError:
            self._json({"error": "body must be JSON"}, HTTPStatus.BAD_REQUEST)
            return

        question = str(payload.get("question") or "").strip()
        if not question:
            self._json({"error": "question is required"}, HTTPStatus.BAD_REQUEST)
            return

        try:
            result = self.answerer.answer(question)
        except LLMError as exc:
            self._json({"error": str(exc)}, HTTPStatus.BAD_GATEWAY)
            return

        self._json(result)

    def _static(self, path: str) -> None:
        if path in ("", "/"):
            path = "/index.html"

        candidate = (self.root / path.lstrip("/")).resolve()
        try:
            candidate.relative_to(self.root.resolve())
        except ValueError:
            self.send_error(HTTPStatus.FORBIDDEN)
            return

        if not candidate.is_file():
            self.send_error(HTTPStatus.NOT_FOUND)
            return

        body = candidate.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", _CONTENT_TYPES.get(candidate.suffix, "application/octet-stream"))
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, payload: dict[str, Any], status: HTTPStatus = HTTPStatus.OK) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: Any) -> None:
        print(f"{self.address_string()} {format % args}")


def serve(port: int, db: str, *, offline: bool, top_k: int, min_score: float) -> None:
    root = _FRONTEND / "dist" if (_FRONTEND / "dist").is_dir() else _FRONTEND
    handler = type(
        "BoundApiHandler",
        (ApiHandler,),
        {
            "root": root,
            "answerer": Answerer(db, offline=offline, top_k=top_k, min_score=min_score),
        },
    )
    server = ThreadingHTTPServer(("127.0.0.1", port), handler)
    mode = "offline" if offline else "api"
    print(f"serving {root}")
    print(f"open http://127.0.0.1:{port}   (mode: {mode})")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nstopped")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="yupilot-server")
    parser.add_argument("--port", type=int, default=8787)
    parser.add_argument("--db", default=str(Path(".index") / "index.db"))
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--top-k", type=int, default=5)
    parser.add_argument("--min-score", type=float, default=0.15)
    args = parser.parse_args(argv)

    if not Path(args.db).exists():
        print(f"index not found: {args.db}")
        print("run: python -m app.cli index" + (" --offline" if args.offline else ""))
        return 1

    serve(args.port, args.db, offline=args.offline, top_k=args.top_k, min_score=args.min_score)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
