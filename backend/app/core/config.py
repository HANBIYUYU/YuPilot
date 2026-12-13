from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


def _load_dotenv(path: Path) -> None:
    if not path.is_file():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


if os.getenv("YUPILOT_IGNORE_DOTENV") != "1":
    _load_dotenv(Path(__file__).resolve().parents[3] / ".env")


def _flag(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    app_name: str = "YuPilot"
    debug: bool = True

    model_provider: str = "api"
    model_base_url: str = ""
    model_api_key: str = ""
    model_name: str = ""

    embedding_base_url: str = ""
    embedding_api_key: str = ""
    embedding_model_name: str = ""
    embedding_dimension: int = 0

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            app_name=os.getenv("APP_NAME", "YuPilot"),
            debug=_flag("DEBUG", True),
            model_provider=os.getenv("MODEL_PROVIDER", "api"),
            model_base_url=os.getenv("MODEL_BASE_URL", "").rstrip("/"),
            model_api_key=os.getenv("MODEL_API_KEY", ""),
            model_name=os.getenv("MODEL_NAME", ""),
            embedding_base_url=os.getenv("EMBEDDING_BASE_URL", "").rstrip("/"),
            embedding_api_key=os.getenv("EMBEDDING_API_KEY", ""),
            embedding_model_name=os.getenv("EMBEDDING_MODEL_NAME", ""),
            embedding_dimension=int(os.getenv("EMBEDDING_DIMENSION", "0") or 0),
        )

    def chat_configured(self) -> bool:
        return bool(self.model_base_url and self.model_api_key and self.model_name)

    def embedding_configured(self) -> bool:
        return bool(self.embedding_base_url and self.embedding_api_key and self.embedding_model_name)


settings = Settings.from_env()
