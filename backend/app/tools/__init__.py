from __future__ import annotations

from app.tools import lookup_issue, search_knowledge
from app.tools.executor import ToolCall, ToolExecutor, ToolResult, validate_arguments
from app.tools.registry import ToolDefinition, ToolRegistry


def build_default_registry() -> ToolRegistry:
    registry = ToolRegistry()
    search_knowledge.register(registry)
    lookup_issue.register(registry)
    return registry


__all__ = [
    "ToolCall",
    "ToolDefinition",
    "ToolExecutor",
    "ToolRegistry",
    "ToolResult",
    "build_default_registry",
    "validate_arguments",
]
