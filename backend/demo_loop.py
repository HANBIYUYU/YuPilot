from __future__ import annotations

import json

from app.agent.tool_loop import run_tool_loop
from app.tools import ToolExecutor, build_default_registry


class FakeModel:
    def __init__(self, replies: list[dict]) -> None:
        self.replies = list(replies)
        self.turn = 0

    def __call__(self, messages: list[dict]) -> dict:
        self.turn += 1
        reply = self.replies.pop(0)
        action = "要调工具" if reply.get("tool_calls") else "给出最终回答"
        print(f"  [第 {self.turn} 轮] 模型收到 {len(messages)} 条消息 -> {action}")
        return reply


def tool_call(name: str, arguments: str, call_id: str = "call_1") -> dict:
    return {
        "role": "assistant",
        "content": None,
        "tool_calls": [
            {
                "id": call_id,
                "type": "function",
                "function": {"name": name, "arguments": arguments},
            }
        ],
    }


def main() -> None:
    replies = [
        tool_call("search_knowledge", json.dumps({"query": "docker MODEL_API_KEY"})),
        {
            "role": "assistant",
            "content": "容器启动时没拿到 MODEL_API_KEY：docker run 时用 -e 传进去（对应已知问题 YP-201）。",
        },
    ]
    executor = ToolExecutor(build_default_registry())
    question = "docker 起不来，说 MODEL_API_KEY missing"

    print(f"[用户] {question}")
    result = run_tool_loop(
        FakeModel(replies),
        [{"role": "user", "content": question}],
        executor,
    )

    for message in result.messages:
        role = message.get("role")
        if role == "tool":
            payload = json.loads(message["content"])
            print(f"  [工具 {message['name']}] ok={payload['ok']}")
            if payload["ok"]:
                for row in payload["result"]["results"]:
                    print(f"      - {row['title']} (score={row['score']})")
            else:
                print(f"      {payload['error']}")
        elif role == "assistant" and message.get("tool_calls"):
            for call in message["tool_calls"]:
                print(f"  [模型要调] {call['function']['name']}({call['function']['arguments']})")

    print(f"\n[结果] stopped={result.stopped} iterations={result.iterations}")
    print(f"[结果] answer={result.answer}")


if __name__ == "__main__":
    main()
