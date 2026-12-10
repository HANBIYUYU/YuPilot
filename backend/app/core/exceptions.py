from __future__ import annotations


class AppError(Exception):
    pass


class ToolError(AppError):
    pass


class ToolNotFoundError(ToolError):
    def __init__(self, name: str, available: list[str] | None = None) -> None:
        self.name = name
        self.available = available or []
        detail = f"unknown tool: {name!r}"
        if self.available:
            detail += f"; available tools: {', '.join(self.available)}"
        super().__init__(detail)


class ToolArgumentError(ToolError):
    pass


class ToolExecutionError(ToolError):
    pass
