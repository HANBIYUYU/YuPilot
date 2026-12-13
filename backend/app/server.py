from __future__ import annotations

import argparse
import copy
import json
import os
import time
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

from app.agent.prompts import system_prompt, user_prompt
from app.core.config import Settings
from app.core.copy import t
from app.core.paths import copy_dir, corpus_dir, frontend_dir
from app.llm.base import LLMError
from app.llm.provider import build_chat, build_embeddings, is_lexical
from app.agent.streaming import stream_answer
from app.agent.tool_loop import run_tool_loop
from app.rag.evidence import has_evidence
from app.rag.loader import load_documents
from app.rag.retriever import Hit, Retriever
from app.rag.store import VectorStore
from app.tools.executor import ToolExecutor
from app.tools.session import build_session_registry

_BACKEND = Path(__file__).resolve().parents[1]
_FRONTEND = frontend_dir()

_ENV_FIELDS = {
    "chat_base_url": "MODEL_BASE_URL",
    "chat_model": "MODEL_NAME",
    "chat_api_key": "MODEL_API_KEY",
    "embed_base_url": "EMBEDDING_BASE_URL",
    "embed_model": "EMBEDDING_MODEL_NAME",
    "embed_api_key": "EMBEDDING_API_KEY",
    "embed_dimension": "EMBEDDING_DIMENSION",
    "allow_inference": "ALLOW_INFERENCE",
    "corpus_dir": "CORPUS_DIR",
    "corpus_exclude": "CORPUS_EXCLUDE",
}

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

_REFUSAL = t("server.refusal")


def _env_path() -> Path:
    override = os.getenv("YUPILOT_CONFIG")
    if override:
        return Path(override)
    return _BACKEND.parent / ".env"


def _read_env() -> dict[str, str]:
    path = _env_path()
    if not path.is_file():
        return {}
    values: dict[str, str] = {}
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        values[key.strip()] = value.strip()
    return values


def _write_env(updates: dict[str, str]) -> None:
    path = _env_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    values = _read_env()
    values.update(updates)
    body = "\n".join(f"{key}={value}" for key, value in values.items())
    path.write_text(f"# Written by the YuPilot settings panel\n{body}\n", encoding="utf-8")
    for key, value in values.items():
        os.environ[key] = value


def _allow_inference() -> bool:
    return os.getenv("ALLOW_INFERENCE", "1").strip().lower() in {"1", "true", "yes", "on"}


def _min_chars() -> int:
    return int(os.getenv("CHUNK_MIN_CHARS", "0") or 0)


def _masked(secret: str) -> str:
    if not secret:
        return ""
    return f"***{secret[-4:]}" if len(secret) > 8 else "***"



class Answerer:
    def __init__(
        self,
        db: str | Path,
        *,
        offline: bool,
        top_k: int = 8,
        min_score: float | None = None,
        config: Settings | None = None,
    ) -> None:
        self.db = Path(db)
        self.offline = offline
        self.top_k = top_k
        self.min_score = min_score
        self.config = config
        self.histories: dict[str, list[dict[str, Any]]] = {}
        self.calls: dict[str, list[dict[str, Any]]] = {}
        self.context_window = int(os.getenv("MODEL_CONTEXT_WINDOW", "131072"))

    def _history(self, session_id: str) -> list[dict[str, Any]]:
        return self.histories.setdefault(session_id, [])

    def reset(self, session_id: str) -> None:
        self.histories.pop(session_id, None)

    def _remember(self, session_id: str, question: str, answer: str | None) -> None:
        if not answer:
            return
        history = self._history(session_id)
        history.append({"role": "user", "content": question})
        history.append({"role": "assistant", "content": answer[:1200]})
        del history[:-8]

    def _stats(self, chat: Any, started: float, rounds: int, steps: int) -> dict[str, Any]:
        elapsed = max(time.perf_counter() - started, 0.001)
        usage = getattr(chat, "usage", None)
        prompt_tokens = getattr(usage, "prompt_tokens", 0)
        completion_tokens = getattr(usage, "completion_tokens", 0)
        cache_hit = getattr(usage, "cache_hit", 0)
        return {
            "rounds": rounds,
            "steps": steps,
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "total_tokens": prompt_tokens + completion_tokens,
            "cache_hit_tokens": cache_hit,
            "cache_rate": round(cache_hit / prompt_tokens, 4) if prompt_tokens else 0.0,
            "elapsed_ms": int(elapsed * 1000),
            "tokens_per_second": round(completion_tokens / elapsed, 1),
            "context_used": round(prompt_tokens / self.context_window, 4) if self.context_window else 0.0,
            "context_window": self.context_window,
        }

    def answer(self, question: str, session_id: str = "default") -> dict[str, Any]:
        config = self.config or Settings.from_env()
        embeddings = build_embeddings(config, offline=self.offline)
        lexical = is_lexical(embeddings)
        threshold = self.min_score if self.min_score is not None else (0.15 if lexical else 0.05)
        started = time.perf_counter()

        with VectorStore(self.db) as store:
            retriever = Retriever(store, embeddings)

            if not config.chat_configured():
                hits = retriever.search(question, self.top_k, require_overlap=lexical)
                sources = [_as_source(number, hit) for number, hit in enumerate(hits, start=1)]
                if not has_evidence(hits, min_score=threshold):
                    return {"answer": _REFUSAL, "sources": sources, "mode": "refused", "refused": True}
                return {"answer": _passages_only(hits), "sources": sources, "mode": "retrieval", "refused": False}

            sink: list[dict[str, Any]] = []
            registry = build_session_registry(
                retriever, sink, lexical=lexical, corpus_root=corpus_dir()
            )
            executor = ToolExecutor(registry)
            chat = build_chat(config)

            def chat_fn(messages: list[dict[str, Any]]) -> dict[str, Any]:
                return chat.complete(messages, tools=registry.openai_schemas())

            messages = [
                {"role": "system", "content": t("prompts.agentSystem")},
                *self._history(session_id),
                {"role": "user", "content": question},
            ]

            try:
                result = run_tool_loop(chat_fn, messages, executor, max_iterations=6)
            except LLMError as exc:
                if exc.status is not None and 400 <= exc.status < 500:
                    return self._single_shot(question, retriever, lexical, config, threshold)
                raise

            sources = _dedupe_sources(sink)
            if result.answer:
                self._remember(session_id, question, result.answer)
                return {
                    "answer": result.answer,
                    "sources": sources,
                    "mode": "model",
                    "refused": False,
                    "stats": self._stats(chat, started, result.iterations, len(result.tool_results)),
                }

            if sink:
                forced = _force_answer(chat, question, sink)
                if forced:
                    self._remember(session_id, question, forced)
                    return {
                        "answer": forced,
                        "sources": sources,
                        "mode": "model",
                        "refused": False,
                        "stats": self._stats(chat, started, 6, len(result.tool_results)),
                    }

            return {"answer": _REFUSAL, "sources": sources, "mode": "refused", "refused": True}

    def _single_shot(
        self,
        question: str,
        retriever: Retriever,
        lexical: bool,
        config: Settings,
        threshold: float,
    ) -> dict[str, Any]:
        hits = retriever.search(question, self.top_k, require_overlap=lexical)
        sources = [_as_source(number, hit) for number, hit in enumerate(hits, start=1)]
        if not has_evidence(hits, min_score=threshold):
            return {"answer": _REFUSAL, "sources": sources, "mode": "refused", "refused": True}
        reply = build_chat(config).complete(
            [
                {"role": "system", "content": system_prompt(allow_inference=_allow_inference())},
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


def _force_answer(chat: Any, question: str, sink: list[dict[str, Any]]) -> str:
    blocks = [
        f"[S{index}] {entry['title']} / {entry['heading'] or 'body'}（{entry['source']}）\n{entry['snippet']}"
        for index, entry in enumerate(sink, start=1)
    ]
    prompt = (
        t("prompts.forceAnswer")
        + "\n\n"
        + "\n\n".join(blocks)
        + f"\n\n{t('prompts.userQuestion')}：{question}"
    )
    reply = chat.complete([{"role": "user", "content": prompt}])
    return (reply.get("content") or "").strip()


def _final_prompt(question: str, sink: list[dict[str, Any]]) -> str:
    if not sink:
        return t("prompts.noEvidence")
    by_score = sorted(sink, key=lambda item: item.get("score", 0), reverse=True)[:4]
    recent = sink[-4:]
    picked: list[dict[str, Any]] = []
    for entry in by_score + recent:
        if entry not in picked:
            picked.append(entry)
    blocks = [
        f"[S{index}] {entry['title']} / {entry['heading'] or 'body'}\n{entry['snippet'][:260]}"
        for index, entry in enumerate(picked, start=1)
    ]
    return (
        t("prompts.forceAnswer")
        + "\n\n"
        + "\n\n".join(blocks)
        + f"\n\n{t('prompts.userQuestion')}：{question}"
    )


def _dedupe_sources(sink: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen: set[str] = set()
    sources: list[dict[str, Any]] = []
    for entry in sink:
        if entry["chunk_id"] in seen:
            continue
        seen.add(entry["chunk_id"])
        sources.append(
            {
                "n": len(sources) + 1,
                "title": entry["title"],
                "heading": entry["heading"] or "body",
                "source": entry["source"],
                "snippet": entry["snippet"],
                "score": entry["score"],
            }
        )
    return sources[:10]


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
        if path == "/api/settings":
            self._json(self._settings_payload())
            return
        if path == "/api/calls":
            self._json(self._calls_payload())
            return
        self._static(path)

    def do_POST(self) -> None:
        path = urlparse(self.path).path
        if path not in ("/api/ask", "/api/ask/stream", "/api/settings", "/api/reindex", "/api/client-log", "/api/session/reset"):
            self.send_error(HTTPStatus.NOT_FOUND)
            return

        length = int(self.headers.get("Content-Length") or 0)
        if length > 64_000:
            self.send_error(HTTPStatus.REQUEST_ENTITY_TOO_LARGE)
            return

        try:
            payload = json.loads(self.rfile.read(length) or b"{}")
        except json.JSONDecodeError:
            self._json({"error": t("server.bodyMustBeJson")}, HTTPStatus.BAD_REQUEST)
            return
        if not isinstance(payload, dict):
            self._json({"error": "body must be a JSON object"}, HTTPStatus.BAD_REQUEST)
            return

        try:
            if path == "/api/settings":
                self._json(self._save_settings(payload))
                return
            if path == "/api/reindex":
                self._json(self._reindex())
                return
            if path == "/api/ask/stream":
                self._stream_ask(payload)
                return
            if path == "/api/calls":
                self._json(self._calls_payload())
                return
            if path == "/api/session/reset":
                self.answerer.reset(str(payload.get("session") or "default"))
                self._json({"ok": True})
                return
            if path == "/api/client-log":
                print(f"[client] {payload.get('message')} {payload.get('detail')}", flush=True)
                self._json({"ok": True})
                return

            question = str(payload.get("question") or "").strip()
            if not question:
                self._json({"error": t("server.questionRequired")}, HTTPStatus.BAD_REQUEST)
                return
            session_id = str(payload.get("session") or "default")
            self._json(self.answerer.answer(question, session_id))
        except LLMError as exc:
            self._json({"error": str(exc), "detail": exc.body}, HTTPStatus.BAD_GATEWAY)
        except (ValueError, FileNotFoundError) as exc:
            self._json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)

    def _calls_payload(self) -> dict[str, Any]:
        query = parse_qs(urlparse(self.path).query)
        session_id = (query.get("session") or ["default"])[0]
        calls = self.answerer.calls.get(session_id, [])
        try:
            index = int((query.get("index") or ["-1"])[0])
        except ValueError:
            index = -1
        if index >= 0:
            if index >= len(calls):
                return {"error": "no such call"}
            return {"count": len(calls), "call": calls[index]}
        return {
            "count": len(calls),
            "calls": [
                {
                    "index": position,
                    "kind": call["kind"],
                    "tools": call["tools"],
                    "chars": call["chars"],
                    "summary": call.get("summary", []),
                }
                for position, call in enumerate(calls)
            ],
        }

    def _sse_start(self) -> None:
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "close")
        self.end_headers()

    def _sse(self, event: dict[str, Any]) -> None:
        payload = json.dumps(event, ensure_ascii=False)
        self.wfile.write(f"data: {payload}\n\n".encode("utf-8"))
        self.wfile.flush()

    def _stream_ask(self, payload: dict[str, Any]) -> None:
        question = str(payload.get("question") or "").strip()
        if not question:
            self._json({"error": t("server.questionRequired")}, HTTPStatus.BAD_REQUEST)
            return

        config = Settings.from_env()
        if not config.chat_configured():
            self._json({"error": t("server.chatNotConfigured")}, HTTPStatus.BAD_REQUEST)
            return

        embeddings = build_embeddings(config, offline=self.answerer.offline)
        lexical = is_lexical(embeddings)
        sink: list[dict[str, Any]] = []
        session_id = str(payload.get("session") or "default")
        calls: list[dict[str, Any]] = []

        def record_call(kind: str, messages: list[dict[str, Any]], tools: list[dict[str, Any]] | None) -> None:
            snapshot = copy.deepcopy(messages)
            calls.append(
                {
                    "kind": kind,
                    "messages": snapshot,
                    "tools": len(tools or []),
                    "chars": len(json.dumps(snapshot, ensure_ascii=False)),
                    "summary": [
                        {
                            "role": str(message.get("role")),
                            "chars": len(json.dumps(message, ensure_ascii=False)),
                        }
                        for message in snapshot
                    ],
                }
            )

        started = time.perf_counter()
        answer_parts: list[str] = []
        rounds = 0
        steps = 0
        chat = None

        self._sse_start()
        try:
            with VectorStore(self.answerer.db) as store:
                retriever = Retriever(store, embeddings)
                registry = build_session_registry(
                    retriever, sink, lexical=lexical, corpus_root=corpus_dir()
                )
                executor = ToolExecutor(registry)
                chat = build_chat(config)
                for event in stream_answer(
                    chat,
                    registry,
                    executor,
                    question,
                    history=self.answerer._history(session_id),
                    final_prompt=lambda value: _final_prompt(value, sink),
                    on_call=record_call,
                ):
                    if event.get("type") == "delta":
                        answer_parts.append(str(event.get("text") or ""))
                    elif event.get("type") == "steps":
                        rounds = int(event.get("rounds") or 0)
                        steps = int(event.get("steps") or 0)
                        continue
                    self._sse(event)
            answer_text = "".join(answer_parts).strip()
            self.answerer._remember(session_id, question, answer_text or None)
            self.answerer.calls[session_id] = calls
            self._sse({"type": "sources", "sources": _dedupe_sources(sink)})
            self._sse({"type": "calls", "count": len(calls)})
            if chat is not None:
                self._sse({"type": "stats", "stats": self.answerer._stats(chat, started, rounds, steps)})
            self._sse({"type": "done"})
        except (BrokenPipeError, ConnectionResetError):
            return
        except LLMError as exc:
            self._safe_sse({"type": "error", "message": str(exc), "detail": exc.body})
        except Exception as exc:  # noqa: BLE001
            self._safe_sse({"type": "error", "message": str(exc)})

    def _safe_sse(self, event: dict[str, Any]) -> None:
        try:
            self._sse(event)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _settings_payload(self) -> dict[str, Any]:
        config = Settings.from_env()
        index = {"chunks": 0, "width": 0}
        if Path(self.answerer.db).exists():
            with VectorStore(self.answerer.db) as store:
                index = {"chunks": store.count(), "width": store.vector_width()}
        return {
            "chat": {
                "base_url": config.model_base_url,
                "model": config.model_name,
                "key": _masked(config.model_api_key),
                "configured": config.chat_configured(),
            },
            "embedding": {
                "base_url": config.embedding_base_url,
                "model": config.embedding_model_name,
                "key": _masked(config.embedding_api_key),
                "dimension": config.embedding_dimension,
                "configured": config.embedding_configured(),
            },
            "index": index,
            "corpus": {
                "dir": str(corpus_dir()),
                "exclude": os.getenv("CORPUS_EXCLUDE", ""),
            },
            "inference": {"allow": _allow_inference()},
            "offline_forced": self.answerer.offline,
            "env_path": str(_env_path()),
        }

    def _save_settings(self, payload: dict[str, Any]) -> dict[str, Any]:
        updates: dict[str, str] = {}
        for field, env_key in _ENV_FIELDS.items():
            if field not in payload:
                continue
            value = payload[field]
            if isinstance(value, bool):
                updates[env_key] = "1" if value else "0"
            else:
                updates[env_key] = "" if value is None else str(value).strip()
        _write_env(updates)
        return {"ok": True, **self._settings_payload()}

    def _reindex(self) -> dict[str, Any]:
        config = Settings.from_env()
        embeddings = build_embeddings(config, offline=self.answerer.offline)
        documents = load_documents(corpus_dir())
        with VectorStore(self.answerer.db) as store:
            stats = Retriever(store, embeddings).index(documents, min_chars=_min_chars())
        return {
            "documents": stats.documents,
            "chunks": stats.chunks,
            "dimension": stats.dimension,
            "lexical": is_lexical(embeddings),
        }

    def _static(self, path: str) -> None:
        if path.startswith("/copy/"):
            self._serve_file(copy_dir() / path[len("/copy/"):], copy_dir())
            return
        if path in ("", "/"):
            path = "/index.html"
        self._serve_file(self.root / path.lstrip("/"), self.root)

    def _serve_file(self, candidate: Path, root: Path) -> None:
        resolved = candidate.resolve()
        try:
            resolved.relative_to(root.resolve())
        except ValueError:
            self.send_error(HTTPStatus.FORBIDDEN)
            return

        if not resolved.is_file():
            self.send_error(HTTPStatus.NOT_FOUND)
            return

        body = resolved.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", _CONTENT_TYPES.get(resolved.suffix, "application/octet-stream"))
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


def serve(port: int, db: str, *, offline: bool, top_k: int, min_score: float | None) -> None:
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
    parser.add_argument("--top-k", type=int, default=8)
    parser.add_argument("--min-score", type=float, default=None)
    args = parser.parse_args(argv)

    if not Path(args.db).exists():
        print(f"index not found: {args.db}")
        print("run: python -m app.cli index" + (" --offline" if args.offline else ""))
        return 1

    serve(args.port, args.db, offline=args.offline, top_k=args.top_k, min_score=args.min_score)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
