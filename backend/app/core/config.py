from typing import Literal
from pydantic_settings import BaseSettings,SettingsConfigDict

class Settings(BaseSettings):
    app_name: str = "YuPilot"
    debug: bool = True

    model_provider: Literal["api","local"] = "api"
    model_base_url: str | None = None
    model_api_key: str | None = None
    model_name: str | None = None

    model_config = SettingsConfigDict(
        env_file = ".env",
        env_file_encoding = "utf-8",
        extra = "ignore",
    )

settings = Settings()