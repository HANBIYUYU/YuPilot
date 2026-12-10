from __future__ import annotations

import unittest
from typing import Any

from app.agent.tool_loop import run_tool_loop
from app.tools import ToolExecutor, build_default_registry


def tool_call(name: str, arguments: str, call_id: str = "call_1") -> dict[str, Any]:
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


def answer(text: str) -> dict[str, Any]:
    return {"role": "assistant", "content": text}


class ScriptedModel:
    def __init__(self, replies: list[dict[str, Any]]) -> None:
        self._replies = list(replies)
        self.seen: list[list[dict[str, Any]]] = []

    def __call__(self, messages: list[dict[str, Any]]) -> dict[str, Any]:
        self.seen.append([dict(message) for message in messages])
        if not self._replies:
            raise AssertionError("model was called more times than scripted")
        return self._replies.pop(0)


class ToolLoopTest(unittest.TestCase):
    def setUp(self) -> None:
        self.executor = ToolExecutor(build_default_registry())
        self.messages = [{"role": "user", "content": "docker image says MODEL_API_KEY missing"}]

    def test_answers_after_a_single_tool_call(self) -> None:
        model = ScriptedModel(
            [
                tool_call("search_knowledge", '{"query": "MODEL_API_KEY docker"}'),
                answer("Pass the key with -e MODEL_API_KEY=... (see YP-201)."),
            ]
        )

        result = run_tool_loop(model, self.messages, self.executor)

        self.assertTrue(result.ok)
        self.assertEqual(result.stopped, "answer")
        self.assertEqual(result.iterations, 2)
        self.assertEqual(len(result.tool_results), 1)
        self.assertTrue(result.tool_results[0].ok)
        self.assertIn("MODEL_API_KEY", result.answer or "")

    def test_tool_result_is_fed_back_before_the_model_answers(self) -> None:
        model = ScriptedModel(
            [
                tool_call("search_knowledge", '{"query": "token expired"}'),
                answer("Refresh the token and restart the process."),
            ]
        )

        run_tool_loop(model, self.messages, self.executor)

        tool_messages = [m for m in model.seen[1] if m["role"] == "tool"]
        self.assertEqual(len(tool_messages), 1)
        self.assertIn('"ok": true', tool_messages[0]["content"])

    def test_tool_error_is_returned_to_the_model_not_raised(self) -> None:
        model = ScriptedModel(
            [
                tool_call("search_magic", '{"query": "x"}'),
                answer("I do not have enough evidence to answer that."),
            ]
        )

        result = run_tool_loop(model, self.messages, self.executor)

        self.assertTrue(result.ok)
        self.assertFalse(result.tool_results[0].ok)
        self.assertEqual(result.tool_results[0].error_type, "tool_not_found")
        self.assertIn("tool_not_found", model.seen[1][-1]["content"])

    def test_identical_repeated_call_stops_the_loop(self) -> None:
        repeat = tool_call("search_knowledge", '{"query": "webhook timeout"}')
        model = ScriptedModel([repeat, repeat, answer("should never be reached")])

        result = run_tool_loop(model, self.messages, self.executor)

        self.assertFalse(result.ok)
        self.assertEqual(result.stopped, "duplicate_tool_call")
        self.assertEqual(result.iterations, 2)
        self.assertEqual(result.tool_results[-1].error_type, "duplicate_tool_call")

    def test_iteration_cap_is_enforced(self) -> None:
        replies = [
            tool_call("search_knowledge", f'{{"query": "attempt {index}"}}', f"call_{index}")
            for index in range(5)
        ]
        model = ScriptedModel(replies)

        result = run_tool_loop(model, self.messages, self.executor, max_iterations=3)

        self.assertFalse(result.ok)
        self.assertEqual(result.stopped, "max_iterations")
        self.assertEqual(result.iterations, 3)
        self.assertIsNone(result.answer)

    def test_empty_reply_is_not_treated_as_an_answer(self) -> None:
        model = ScriptedModel([answer("   ")])

        result = run_tool_loop(model, self.messages, self.executor)

        self.assertFalse(result.ok)
        self.assertEqual(result.stopped, "empty_reply")
        self.assertIsNone(result.answer)

    def test_invalid_iteration_limit_raises(self) -> None:
        with self.assertRaises(ValueError):
            run_tool_loop(ScriptedModel([]), self.messages, self.executor, max_iterations=0)

    def test_call_history_is_not_shared_between_runs(self) -> None:
        call = tool_call("search_knowledge", '{"query": "docker"}')
        model = ScriptedModel([call, answer("first"), call, answer("second")])
        first = run_tool_loop(model, self.messages, self.executor)
        second = run_tool_loop(model, self.messages, self.executor)

        self.assertTrue(first.ok)
        self.assertTrue(second.ok)


if __name__ == "__main__":
    unittest.main()
