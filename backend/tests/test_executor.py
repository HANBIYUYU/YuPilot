from __future__ import annotations

import unittest

from app.core.exceptions import ToolNotFoundError
from app.tools import ToolDefinition, ToolExecutor, ToolRegistry, build_default_registry
from app.tools.executor import ToolCall


def _explode(**_kwargs):
    raise RuntimeError("upstream exploded")


def _huge(**_kwargs):
    return {"payload": "x" * 200_000}


def _registry_with_extra_tools() -> ToolRegistry:
    registry = build_default_registry()
    registry.register(
        ToolDefinition(
            name="explode",
            description="Always raises.",
            parameters={"type": "object", "properties": {}},
            handler=_explode,
        )
    )
    registry.register(
        ToolDefinition(
            name="huge",
            description="Returns a very large payload.",
            parameters={"type": "object", "properties": {}},
            handler=_huge,
        )
    )
    return registry


class ToolRegistryTest(unittest.TestCase):
    def test_duplicate_registration_is_rejected(self) -> None:
        registry = ToolRegistry()
        definition = ToolDefinition(
            name="noop",
            description="Does nothing.",
            parameters={"type": "object", "properties": {}},
            handler=lambda **_kwargs: {},
        )
        registry.register(definition)
        with self.assertRaises(ValueError):
            registry.register(definition)

    def test_get_unknown_tool_raises_and_lists_alternatives(self) -> None:
        registry = build_default_registry()
        with self.assertRaises(ToolNotFoundError) as ctx:
            registry.get("nope")
        self.assertIn("search_knowledge", str(ctx.exception))

    def test_openai_schema_shape(self) -> None:
        schema = build_default_registry().get("search_knowledge").to_openai_schema()
        self.assertEqual(schema["type"], "function")
        self.assertEqual(schema["function"]["name"], "search_knowledge")
        self.assertEqual(schema["function"]["parameters"]["type"], "object")

    def test_parameters_must_be_object_schema(self) -> None:
        with self.assertRaises(ValueError):
            ToolDefinition(
                name="bad",
                description="Bad schema.",
                parameters={"type": "string"},
                handler=lambda **_kwargs: None,
            )


class ToolExecutorTest(unittest.TestCase):
    def setUp(self) -> None:
        self.registry = _registry_with_extra_tools()
        self.executor = ToolExecutor(self.registry, max_result_chars=2_000)

    def test_successful_execution(self) -> None:
        result = self.executor.execute("search_knowledge", '{"query": "docker deploy"}')
        self.assertTrue(result.ok)
        self.assertIsNone(result.error)
        self.assertGreaterEqual(result.content["result_count"], 1)

    def test_optional_argument_default_is_applied(self) -> None:
        result = self.executor.execute("search_knowledge", {"query": "token expired"})
        self.assertTrue(result.ok)
        self.assertLessEqual(result.content["result_count"], 3)

    def test_unknown_tool_is_a_result_not_an_exception(self) -> None:
        result = self.executor.execute("delete_everything", "{}")
        self.assertFalse(result.ok)
        self.assertEqual(result.error_type, "tool_not_found")

    def test_unknown_argument_name(self) -> None:
        result = self.executor.execute("search_knowledge", '{"query": "x", "limit": 5}')
        self.assertFalse(result.ok)
        self.assertEqual(result.error_type, "invalid_arguments")
        self.assertIn("limit", result.error)

    def test_invalid_argument_type(self) -> None:
        result = self.executor.execute("search_knowledge", '{"query": 42}')
        self.assertFalse(result.ok)
        self.assertEqual(result.error_type, "invalid_arguments")
        self.assertIn("expects string", result.error)
        self.assertIn("integer", result.error)

    def test_boolean_is_not_accepted_as_integer(self) -> None:
        result = self.executor.execute("search_knowledge", '{"query": "x", "top_k": true}')
        self.assertFalse(result.ok)
        self.assertIn("boolean", result.error)

    def test_missing_required_argument(self) -> None:
        result = self.executor.execute("lookup_issue", "{}")
        self.assertFalse(result.ok)
        self.assertEqual(result.error_type, "invalid_arguments")
        self.assertIn("missing required", result.error)

    def test_value_out_of_range(self) -> None:
        result = self.executor.execute("search_knowledge", '{"query": "x", "top_k": 99}')
        self.assertFalse(result.ok)
        self.assertIn("<= 10", result.error)

    def test_pattern_violation(self) -> None:
        result = self.executor.execute("lookup_issue", '{"issue_id": "not an id"}')
        self.assertFalse(result.ok)
        self.assertIn("pattern", result.error)

    def test_malformed_json(self) -> None:
        result = self.executor.execute("search_knowledge", '{"query": ')
        self.assertFalse(result.ok)
        self.assertEqual(result.error_type, "invalid_arguments")
        self.assertIn("not valid JSON", result.error)

    def test_json_array_is_rejected(self) -> None:
        result = self.executor.execute("search_knowledge", '["query"]')
        self.assertFalse(result.ok)
        self.assertIn("must be a JSON object", result.error)

    def test_handler_exception_is_contained(self) -> None:
        result = self.executor.execute("explode", "{}")
        self.assertFalse(result.ok)
        self.assertEqual(result.error_type, "tool_execution_error")
        self.assertIn("upstream exploded", result.error)

    def test_oversized_result_is_truncated(self) -> None:
        result = self.executor.execute("huge", "{}")
        self.assertTrue(result.ok)
        self.assertTrue(result.content["truncated"])
        self.assertGreater(result.content["original_chars"], 200_000)
        self.assertLessEqual(len(result.content["preview"]), 2_000)

    def test_tool_message_is_openai_shaped(self) -> None:
        result = self.executor.execute_call(
            ToolCall(name="lookup_issue", arguments='{"issue_id": "YP-123"}', id="call_9")
        )
        message = result.to_message()
        self.assertEqual(message["role"], "tool")
        self.assertEqual(message["tool_call_id"], "call_9")
        self.assertIn('"found": true', message["content"])

    def test_error_message_serialises_as_error_object(self) -> None:
        message = self.executor.execute("nope", "{}").to_message()
        self.assertIn('"ok": false', message["content"])
        self.assertIn('"tool_not_found"', message["content"])


if __name__ == "__main__":
    unittest.main()
