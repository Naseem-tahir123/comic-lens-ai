"""Application settings, sourced from environment variables or a `.env` file (Constitution IV)."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# backend/app/core/config.py -> repo root
REPO_ROOT = Path(__file__).resolve().parents[3]
BACKEND_ROOT = REPO_ROOT / "backend"


class Settings(BaseSettings):
    """Typed runtime configuration. Relative paths are resolved against the repository root."""

    model_config = SettingsConfigDict(
        env_file=(REPO_ROOT / ".env", BACKEND_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    gemini_api_key: SecretStr | None = None
    gemini_model: str = "gemini-2.5-flash"
    ocr_concurrency: int = Field(default=4, ge=1)
    ocr_max_retries: int = Field(default=4, ge=0)
    detector_path: Path = Path("model/comic-text-segmenter.pt")
    detector_conf: float = Field(default=0.25, ge=0.0, le=1.0)
    fonts_dir: Path = Path("fonts")
    match_threshold: float = Field(default=0.7, ge=0.0, le=1.0)
    reading_direction: Literal["ltr", "rtl"] = "ltr"
    data_dir: Path = Path("data")

    @field_validator("detector_path", "fonts_dir", "data_dir")
    @classmethod
    def _resolve_against_repo(cls, value: Path) -> Path:
        return value if value.is_absolute() else (REPO_ROOT / value).resolve()


@lru_cache
def get_settings() -> Settings:
    """Return the process-wide settings instance."""
    return Settings()
