"""Environment-driven configuration shared by the CLI, API and UI."""

from __future__ import annotations

import os
from dataclasses import dataclass, field


def env_bool(name: str, default: bool = False) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def env_int(name: str, default: int) -> int:
    raw = os.environ.get(name)
    try:
        return int(raw) if raw is not None else default
    except ValueError:
        return default


@dataclass
class Settings:
    """Runtime defaults. Everything stays local unless an operator changes this."""

    ocr: bool = False
    ocr_languages: list[str] = field(default_factory=lambda: ["eng"])
    dpi: int = 200
    max_pages: int = 500
    max_file_size_mb: int = 100
    min_confidence: str = "review"
    enable_ner: bool = False
    enable_presidio: bool = False
    local_only: bool = True
    api_key: str | None = None
    host: str = "127.0.0.1"
    port: int = 8000

    @classmethod
    def from_env(cls) -> Settings:
        languages = os.environ.get("MASKMYDOCS_OCR_LANGUAGES", "eng")
        return cls(
            ocr=env_bool("MASKMYDOCS_OCR", False),
            ocr_languages=[part.strip() for part in languages.split(",") if part.strip()],
            dpi=env_int("MASKMYDOCS_DPI", 200),
            max_pages=env_int("MASKMYDOCS_MAX_PAGES", 500),
            max_file_size_mb=env_int("MASKMYDOCS_MAX_FILE_MB", 100),
            min_confidence=os.environ.get("MASKMYDOCS_MIN_CONFIDENCE", "review"),
            enable_ner=env_bool("MASKMYDOCS_ENABLE_NER", False),
            enable_presidio=env_bool("MASKMYDOCS_ENABLE_PRESIDIO", False),
            local_only=env_bool("MASKMYDOCS_LOCAL_ONLY", True),
            api_key=os.environ.get("MASKMYDOCS_API_KEY") or None,
            host=os.environ.get("MASKMYDOCS_HOST", "127.0.0.1"),
            port=env_int("MASKMYDOCS_PORT", 8000),
        )

    def engine_kwargs(self) -> dict:
        return {
            "ocr": self.ocr,
            "ocr_languages": self.ocr_languages,
            "dpi": self.dpi,
            "max_pages": self.max_pages,
            "max_file_size_mb": self.max_file_size_mb,
            "min_confidence": self.min_confidence,
            "enable_ner": self.enable_ner,
            "enable_presidio": self.enable_presidio,
            "local_only": self.local_only,
        }
