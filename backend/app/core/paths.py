from __future__ import annotations

import os
import sys
from pathlib import Path

# This file lives at <repo>/backend/app/core/paths.py
_CORE_DIR = Path(__file__).resolve().parent          # <repo>/backend/app/core
_BACKEND_DIR = _CORE_DIR.parents[1]                  # <repo>/backend
_REPO_DIR = _CORE_DIR.parents[2]                     # <repo>


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def bundle_root() -> Path:
    """Directory that holds bundled data (corpus, frontend) at runtime."""
    if is_frozen():
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    return _REPO_DIR


def corpus_dir() -> Path:
    override = os.getenv("CORPUS_DIR")
    if override:
        return Path(override).expanduser()
    if is_frozen():
        return bundle_root() / "corpus"
    return _BACKEND_DIR / "corpus"


def frontend_dir() -> Path:
    return bundle_root() / "frontend"


def copy_dir() -> Path:
    if is_frozen():
        return bundle_root() / "copy"
    return _BACKEND_DIR / "copy"
