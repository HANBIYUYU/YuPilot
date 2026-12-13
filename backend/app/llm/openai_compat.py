from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any, Sequence

from app.llm.base import LLMError


class OpenAICompatible:
    def __init__(self, base_url: str, api_key: str, timeout: float = 60.0) -> None:
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.timeout = timeout

    def stream(self, path: str, payload: dict[str, Any]):
        url = f"{self.base_url}{path}"
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        request = urllib.request.Request(
            url,
            data=body,
            method="POST",
            headers={
                "Content-Type": "application/json",
                "Accept": "text/event-stream",
                "Authorization": f"Bearer {self.api_key}",
            },
        )
        try:
            response = urllib.request.urlopen(request, timeout=self.timeout)
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")[:500]
            raise LLMError(f"{path} returned HTTP {exc.code}", status=exc.code, body=detail) from None
        except urllib.error.URLError as exc:
            raise LLMError(f"cannot reach {url}: {exc.reason}") from None

        try:
            for raw in response:
                line = raw.decode("utf-8", errors="replace").strip()
                if not line or line.startswith(":"):
                    continue
                if not line.startswith("data:"):
                    continue
                data = line[5:].strip()
                if data == "[DONE]":
                    break
                try:
                    yield json.loads(data)
                except json.JSONDecodeError:
                    continue
        finally:
            response.close()

    def post(self, path: str, payload: dict[str, Any]) -> dict[str, Any]:
        url = f"{self.base_url}{path}"
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        request = urllib.request.Request(
            url,
            data=body,
            method="POST",
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.api_key}",
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")[:500]
            raise LLMError(f"{path} returned HTTP {exc.code}", status=exc.code, body=detail) from None
        except urllib.error.URLError as exc:
            raise LLMError(f"cannot reach {url}: {exc.reason}") from None


class Usage:
    def __init__(self) -> None:
        self.prompt_tokens = 0
        self.completion_tokens = 0
        self.cache_hit = 0
        self.cache_miss = 0

    def add(self, payload: dict[str, Any] | None) -> None:
        if not isinstance(payload, dict):
            return
        self.prompt_tokens += int(payload.get("prompt_tokens") or 0)
        self.completion_tokens += int(payload.get("completion_tokens") or 0)
        self.cache_hit += int(payload.get("prompt_cache_hit_tokens") or 0)
        self.cache_miss += int(payload.get("prompt_cache_miss_tokens") or 0)


class ChatClient:
    def __init__(
        self,
        base_url: str,
        api_key: str,
        model: str,
        temperature: float = 0.0,
        timeout: float = 60.0,
    ) -> None:
        self._http = OpenAICompatible(base_url, api_key, timeout)
        self.model = model
        self.temperature = temperature
        self.usage = Usage()

    def stream(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
    ):
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "temperature": self.temperature,
            "stream": True,
            "stream_options": {"include_usage": True},
        }
        if tools:
            payload["tools"] = tools
        for chunk in self._http.stream("/chat/completions", payload):
            self.usage.add(chunk.get("usage"))
            choices = chunk.get("choices") or []
            if not choices:
                continue
            delta = choices[0].get("delta") or {}
            content = delta.get("content")
            if content:
                yield content

    def complete(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "temperature": self.temperature,
        }
        if tools:
            payload["tools"] = tools
        data = self._http.post("/chat/completions", payload)
        self.usage.add(data.get("usage"))
        choices = data.get("choices") or []
        if not choices:
            raise LLMError("response contained no choices", body=json.dumps(data)[:500])
        return choices[0]["message"]


class EmbeddingClient:
    def __init__(
        self,
        base_url: str,
        api_key: str,
        model: str,
        dimension: int = 0,
        timeout: float = 60.0,
    ) -> None:
        self._http = OpenAICompatible(base_url, api_key, timeout)
        self.model = model
        self.dimension = dimension

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        if not texts:
            return []
        data = self._http.post("/embeddings", {"model": self.model, "input": list(texts)})
        rows = data.get("data") or []
        rows.sort(key=lambda row: row.get("index", 0))
        vectors = [row["embedding"] for row in rows]
        if len(vectors) != len(texts):
            raise LLMError(
                f"expected {len(texts)} embeddings, received {len(vectors)}",
                body=json.dumps(data)[:500],
            )
        if self.dimension == 0 and vectors:
            self.dimension = len(vectors[0])
        return vectors
