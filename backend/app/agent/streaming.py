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
    history: list[dict[str, Any]] | None = None,
    max_rounds: int = 6,
    final_prompt: Callable[[str], str] | None = None,
    on_call: Callable[[str, list[dict[str, Any]], list[dict[str, Any]] | None], None] | None = None,
) -> Iterator[dict[str, Any]]:
    conversation: list[dict[str, Any]] = [
        {"role": "system", "content": t("prompts.agentSystem")},
        *(history or []),
        {"role": "user", "content": question},
    ]
    rounds = 0
    steps = 0

    tools = registry.openai_schemas()
    for _round in range(max_rounds):
        rounds += 1
        if on_call is not None:
            on_call("tool-round", conversation, tools)
        reply = chat.complete(conversation, tools=tools)
        conversation.append(reply)
        calls = reply.get("tool_calls") or []
        if not calls:
            break

        for call in calls:
            function = call.get("function") or {}
            name = function.get("name") or ""
            arguments = function.get("arguments") or "{}"
            steps += 1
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

    yield {"type": "steps", "rounds": rounds, "steps": steps}

    if final_prompt is not None:
        conversation = [
            {"role": "system", "content": t("prompts.agentSystem")},
            {"role": "user", "content": final_prompt(question)},
        ]

    if on_call is not None:
        on_call("final", conversation, None)

    for text in chat.stream(conversation):
        yield {"type": "delta", "text": text}
