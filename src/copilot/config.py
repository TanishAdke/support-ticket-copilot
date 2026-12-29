"""Runtime configuration loaded from environment variables."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """Application settings with safe local-first defaults."""

    model_config = SettingsConfigDict(
        env_file=REPO_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    llm_mode: Literal["local", "openai_compatible"] = "local"
    llm_api_key: str = ""
    llm_base_url: str = "https://api.openai.com/v1"
    fast_model: str = "gpt-4o-mini"
    reasoning_model: str = "gpt-4o"

    database_path: Path = Path("data/copilot.db")
    approval_secret: str = "dev-only-change-me-before-deploy"
    approval_ttl_seconds: int = 300
    max_tool_iterations: int = 5
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    @property
    def resolved_database_path(self) -> Path:
        if self.database_path.is_absolute():
            return self.database_path
        return REPO_ROOT / self.database_path

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
