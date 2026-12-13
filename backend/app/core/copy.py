from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

from app.core.paths import copy_dir

_DEFAULT_LOCALE = "zh-CN"


@lru_cache(maxsize=4)
def _load(locale: str) -> dict[str, Any]:
    path = copy_dir() / f"{locale}.json"
    return json.loads(path.read_text(encoding="utf-8-sig"))


def _lookup(data: dict[str, Any], key: str) -> Any:
    node: Any = data
    for part in key.split("."):
        if not isinstance(node, dict) or part not in node:
            raise KeyError(f"missing copy key: {key}")
        node = node[part]
    return node


def t(key: str, *, locale: str = _DEFAULT_LOCALE, **values: object) -> str:
    template = _lookup(_load(locale), key)
    if not isinstance(template, str):
        raise TypeError(f"copy key is not a string: {key}")
    return template.format(**values) if values else template


def items(key: str, *, locale: str = _DEFAULT_LOCALE) -> list[str]:
    value = _lookup(_load(locale), key)
    if not isinstance(value, list):
        raise TypeError(f"copy key is not a list: {key}")
    return [str(item) for item in value]


def raw(*, locale: str = _DEFAULT_LOCALE) -> dict[str, Any]:
    return _load(locale)
