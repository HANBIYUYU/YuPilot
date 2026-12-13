from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable

from app.tools.executor import ToolCall, ToolExecutor, ToolResult

ChatFn = Callable[[list[dict[str, Any]]], dict[str, Any]]


@dataclass
class LoopResult:
    answer: str | None
    messages: list[dict[str, Any]]
    iterations: int
    stopped: str
    tool_results: list[ToolResult] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return self.stopped == "answer"


def _duplicate_result(name: str, call_id: str) -> ToolResult:
    return ToolResult(
        name=name,
        tool_call_id=call_id,
        ok=False,
        error_type="duplicate_tool_call",
        error=(
            f"{name} was already called with identical arguments; "
            "change the query or answer with the evidence you have"
        ),
    )


def run_tool_loop(
    chat: ChatFn,
    messages: list[dict[str, Any]],
    executor: ToolExecutor,
    *,
    max_iterations: int = 5,
) -> LoopResult:
    if max_iterations < 1:
        raise ValueError("max_iterations must be >= 1")

    conversation: list[dict[str, Any]] = [dict(message) for message in messages]
    seen_calls: set[tuple[str, str]] = set()
    tool_results: list[ToolResult] = []

    for iteration in range(1, max_iterations + 1):
        reply = chat(conversation)
        if not isinstance(reply, dict):
            raise TypeError(f"chat() must return a message dict, got {type(reply).__name__}")
        conversation.append(reply)

        calls = reply.get("tool_calls") or []
        if not calls:
            content = (reply.get("content") or "").strip()
            return LoopResult(
                answer=content or None,
                messages=conversation,
                iterations=iteration,
                stopped="answer" if content else "empty_reply",
                tool_results=tool_results,
            )

        duplicate_count = 0
        for call in calls:
            function = call.get("function") or {}
            name = function.get("name") or ""
            arguments = function.get("arguments") or "{}"
            call_id = call.get("id") or ""

            signature = (name, arguments)
            if signature in seen_calls:
                duplicate_count += 1
                result = _duplicate_result(name, call_id)
            else:
                seen_calls.add(signature)
                result = executor.execute_call(
                    ToolCall(name=name, arguments=arguments, id=call_id)
                )

            tool_results.append(result)
            conversation.append(result.to_message())

        if duplicate_count == len(calls):
            return LoopResult(
                answer=None,
                messages=conversation,
                iterations=iteration,
                stopped="duplicate_tool_call",
                tool_results=tool_results,
            )

    return LoopResult(
        answer=None,
        messages=conversation,
        iterations=max_iterations,
        stopped="max_iterations",
        tool_results=tool_results,
    )
