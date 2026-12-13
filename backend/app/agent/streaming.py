from __future__ import annotations

from typing import Any, Callable, Iterator

from app.core.copy import t
from app.tools.executor import ToolCall, ToolExecutor
from app.tools.registry import ToolRegistry


def _summarize_content(content: Any) -> str:
    if not isinstance(content, dict):
        return ""
    if "count" in content:
        return t("tools.resultCount", count=content.get("count", 0))
    if "text" in content:
        return t("tools.charCount", count=len(str(content["text"])))
    return ""


def stream_answer(
    chat: Any,
    registry: ToolRegistry,
    executor: ToolExecutor,
    question: str,
    *,
    max_rounds: int = 6,
    final_prompt: Callable[[str], str] | None = None,
) -> Iterator[dict[str, Any]]:
    conversation: list[dict[str, Any]] = [
        {"role": "system", "content": t("prompts.agentSystem")},
        {"role": "user", "content": question},
    ]

    for _round in range(max_rounds):
        reply = chat.complete(conversation, tools=registry.openai_schemas())
        conversation.append(reply)
        calls = reply.get("tool_calls") or []
        if not calls:
            break

        for call in calls:
            function = call.get("function") or {}
            name = function.get("name") or ""
            arguments = function.get("arguments") or "{}"
            yield {"type": "tool_call", "name": name, "arguments": arguments}

            result = executor.execute_call(
                ToolCall(name=name, arguments=arguments, id=call.get("id") or "")
            )
            conversation.append(result.to_message())
            yield {
                "type": "tool_result",
                "name": name,
                "ok": result.ok,
                "summary": _summarize_content(result.content) if result.ok else (result.error or ""),
            }

    if final_prompt is not None:
        conversation.append({"role": "user", "content": final_prompt(question)})

    for text in chat.stream(conversation):
        yield {"type": "delta", "text": text}
