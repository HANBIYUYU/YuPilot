from __future__ import annotations

from typing import Any

from app.tools.registry import ToolDefinition, ToolRegistry

_ISSUES: dict[str, dict[str, Any]] = {
    "YP-123": {
        "issue_id": "YP-123",
        "title": "401 token_expired immediately after refresh",
        "status": "fixed",
        "affected_versions": ["1.2.0", "1.2.1"],
        "fixed_in": "1.2.2",
        "summary": (
            "Token refresh wrote the new token to the config file but the running "
            "process kept the old one in memory, so the next request still used the "
            "expired token."
        ),
        "workaround": "Restart the process after `yupilot auth refresh`, or upgrade to 1.2.2+.",
    },
    "YP-201": {
        "issue_id": "YP-201",
        "title": "Docker image fails with MODEL_API_KEY missing",
        "status": "open",
        "affected_versions": ["1.3.0"],
        "fixed_in": None,
        "summary": (
            "The container entrypoint checks MODEL_API_KEY before reading the env file, "
            "so --env-file is ignored when the variable is not exported in the host shell."
        ),
        "workaround": "Pass the key explicitly: docker run -e MODEL_API_KEY=... ",
    },
    "YP-310": {
        "issue_id": "YP-310",
        "title": "Webhook retries stop after the third attempt",
        "status": "fixed",
        "affected_versions": ["1.1.x"],
        "fixed_in": "1.2.0",
        "summary": (
            "The retry counter was persisted in memory instead of the queue, so a "
            "worker restart reset it and the exponential backoff never reached the "
            "fifth attempt."
        ),
        "workaround": "Upgrade to 1.2.0+; no config change needed.",
    },
}


def lookup_issue(issue_id: str) -> dict[str, Any]:
    issue = _ISSUES.get(issue_id.upper())
    if issue is None:
        return {
            "issue_id": issue_id,
            "found": False,
            "hint": "No known issue with this id. Search the knowledge base instead.",
        }
    return {"found": True, **issue}


LOOKUP_ISSUE_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "issue_id": {
            "type": "string",
            "pattern": "^[A-Za-z]+-[0-9]+$",
            "description": "Issue tracker id, for example 'YP-123'.",
        }
    },
    "required": ["issue_id"],
    "additionalProperties": False,
}


def register(registry: ToolRegistry) -> None:
    registry.register(
        ToolDefinition(
            name="lookup_issue",
            description=(
                "Look up a known issue by tracker id to check whether the user's "
                "symptom is a documented bug, and which versions are affected."
            ),
            parameters=LOOKUP_ISSUE_SCHEMA,
            handler=lookup_issue,
        )
    )
