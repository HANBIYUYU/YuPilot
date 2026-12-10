from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass, field
from typing import Any

from app.core.exceptions import ToolArgumentError, ToolExecutionError, ToolNotFoundError
from app.tools.registry import ToolRegistry

_JSON_TYPES: dict[str, type | tuple[type, ...]] = {
    "string": str,
    "integer": int,
    "number": (int, float),
    "boolean": bool,
    "object": dict,
    "array": list,
}


def _json_type_name(value: Any) -> str:
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, int):
        return "integer"
    if isinstance(value, float):
        return "number"
    if isinstance(value, str):
        return "string"
    if isinstance(value, dict):
        return "object"
    if isinstance(value, list):
        return "array"
    if value is None:
        return "null"
    return type(value).__name__


def _validate_value(argument: str, value: Any, spec: dict[str, Any]) -> None:
    expected = spec.get("type")
    if expected in _JSON_TYPES:
        if expected in ("integer", "number") and isinstance(value, bool):
            raise ToolArgumentError(f"argument {argument!r} expects {expected}, got boolean")
        if not isinstance(value, _JSON_TYPES[expected]):
            raise ToolArgumentError(
                f"argument {argument!r} expects {expected}, got {_json_type_name(value)}"
            )

    allowed = spec.get("enum")
    if allowed is not None and value not in allowed:
        raise ToolArgumentError(f"argument {argument!r} must be one of {allowed}, got {value!r}")

    if expected in ("integer", "number") and not isinstance(value, bool):
        if "minimum" in spec and value < spec["minimum"]:
            raise ToolArgumentError(f"argument {argument!r} must be >= {spec['minimum']}, got {value}")
        if "maximum" in spec and value > spec["maximum"]:
            raise ToolArgumentError(f"argument {argument!r} must be <= {spec['maximum']}, got {value}")

    if expected == "string" and isinstance(value, str):
        if "pattern" in spec and re.search(spec["pattern"], value) is None:
            raise ToolArgumentError(
                f"argument {argument!r} must match pattern {spec['pattern']!r}, got {value!r}"
            )
        if "minLength" in spec and len(value) < spec["minLength"]:
            raise ToolArgumentError(f"argument {argument!r} must be at least {spec['minLength']} characters")
        if "maxLength" in spec and len(value) > spec["maxLength"]:
            raise ToolArgumentError(f"argument {argument!r} must be at most {spec['maxLength']} characters")

    if expected == "array" and isinstance(value, list):
        item_spec = spec.get("items")
        if isinstance(item_spec, dict):
            for index, item in enumerate(value):
                _validate_value(f"{argument}[{index}]", value=item, spec=item_spec)

    if expected == "object" and isinstance(value, dict):
        if isinstance(spec.get("properties"), dict):
            validate_arguments(spec, value)


def validate_arguments(schema: dict[str, Any], arguments: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(arguments, dict):
        raise ToolArgumentError(f"arguments must be a JSON object, got {_json_type_name(arguments)}")

    properties: dict[str, Any] = schema.get("properties") or {}
    required: list[str] = schema.get("required") or []

    missing = [key for key in required if key not in arguments]
    if missing:
        raise ToolArgumentError(
            "missing required argument(s): "
            + ", ".join(repr(key) for key in missing)
            + f"; expected: {', '.join(properties) or '(none)'}"
        )

    unknown = [key for key in arguments if key not in properties]
    if unknown and schema.get("additionalProperties") is False:
        raise ToolArgumentError(
            "unknown argument(s): "
            + ", ".join(repr(key) for key in unknown)
            + f"; allowed: {', '.join(properties) or '(none)'}"
        )

    for key, value in arguments.items():
        spec = properties.get(key)
        if isinstance(spec, dict):
            _validate_value(key, value, spec)

    return dict(arguments)


@dataclass
class ToolCall:
    name: str
    arguments: str = "{}"
    id: str = ""


@dataclass
class ToolResult:
    name: str
    tool_call_id: str = ""
    ok: bool = True
    content: Any = None
    error: str | None = None
    error_type: str | None = None
    duration_ms: float = 0.0

    def to_message(self) -> dict[str, Any]:
        payload: dict[str, Any] = {"ok": self.ok}
        if self.ok:
            payload["result"] = self.content
        else:
            payload["error"] = {"type": self.error_type, "message": self.error}
        return {
            "role": "tool",
            "tool_call_id": self.tool_call_id,
            "name": self.name,
            "content": json.dumps(payload, ensure_ascii=False, default=str),
        }


@dataclass
class ToolExecutor:
    registry: ToolRegistry
    max_result_chars: int = 4000
    _stats: dict[str, int] = field(default_factory=dict, repr=False)

    def execute(self, name: str, arguments: str | dict[str, Any] | None = None) -> ToolResult:
        return self._run(name=name, raw_arguments=arguments, tool_call_id="")

    def execute_call(self, call: ToolCall) -> ToolResult:
        return self._run(name=call.name, raw_arguments=call.arguments, tool_call_id=call.id)

    def _run(
        self,
        *,
        name: str,
        raw_arguments: str | dict[str, Any] | None,
        tool_call_id: str,
    ) -> ToolResult:
        started = time.perf_counter()
        try:
            arguments = self._parse_arguments(raw_arguments)
            tool = self.registry.get(name)
            validate_arguments(tool.parameters, arguments)
            output = tool.handler(**arguments)
        except ToolArgumentError as exc:
            return self._failure(name, tool_call_id, "invalid_arguments", str(exc), started)
        except ToolNotFoundError as exc:
            return self._failure(name, tool_call_id, "tool_not_found", str(exc), started)
        except ToolExecutionError as exc:
            return self._failure(name, tool_call_id, "tool_execution_error", str(exc), started)
        except Exception as exc:  # noqa: BLE001
            return self._failure(
                name,
                tool_call_id,
                "tool_execution_error",
                f"{type(exc).__name__}: {exc}",
                started,
            )

        return ToolResult(
            name=name,
            tool_call_id=tool_call_id,
            ok=True,
            content=self._truncate(output),
            duration_ms=round((time.perf_counter() - started) * 1000, 2),
        )

    @staticmethod
    def _parse_arguments(raw_arguments: str | dict[str, Any] | None) -> dict[str, Any]:
        if raw_arguments is None or raw_arguments == "":
            return {}
        if isinstance(raw_arguments, dict):
            return raw_arguments
        if isinstance(raw_arguments, str):
            try:
                parsed = json.loads(raw_arguments)
            except json.JSONDecodeError as exc:
                raise ToolArgumentError(
                    f"arguments are not valid JSON ({exc.msg} at position {exc.pos})"
                ) from None
            if not isinstance(parsed, dict):
                raise ToolArgumentError(f"arguments must be a JSON object, got {_json_type_name(parsed)}")
            return parsed
        raise ToolArgumentError(
            f"arguments must be a JSON object or string, got {_json_type_name(raw_arguments)}"
        )

    def _truncate(self, output: Any) -> Any:
        try:
            serialized = json.dumps(output, ensure_ascii=False, default=str)
        except (TypeError, ValueError):
            return str(output)[: self.max_result_chars]

        if len(serialized) <= self.max_result_chars:
            return output

        return {
            "truncated": True,
            "original_chars": len(serialized),
            "note": f"result truncated to {self.max_result_chars} characters",
            "preview": serialized[: self.max_result_chars],
        }

    def _failure(
        self,
        name: str,
        tool_call_id: str,
        error_type: str,
        message: str,
        started: float,
    ) -> ToolResult:
        return ToolResult(
            name=name,
            tool_call_id=tool_call_id,
            ok=False,
            error=message,
            error_type=error_type,
            duration_ms=round((time.perf_counter() - started) * 1000, 2),
        )
