"""Processor interface implemented by every supported document format."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from maskmydocs.models.document import (
    DocumentMetadata,
    ExtractedDocument,
    RedactionOperation,
)
from maskmydocs.models.entities import Detection, RedactionStyle
from maskmydocs.models.results import HiddenContentFinding


@dataclass
class ProcessorOptions:
    ocr: bool = False
    ocr_engine: str = "auto"
    ocr_languages: tuple[str, ...] = ("eng",)
    dpi: int = 200
    max_pages: int = 500
    max_file_size_mb: int = 100
    ocr_required: bool = False


@dataclass
class RedactionItem:
    detection: Detection
    replacement: str = ""


@dataclass
class RedactionOutcome:
    operations: list[RedactionOperation] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    metadata_sanitized: bool = False
    hidden_content_handled: list[str] = field(default_factory=list)
    supported: bool = True
    notes: list[str] = field(default_factory=list)


class DocumentProcessor(ABC):
    """Parse, inspect and rewrite one document family."""

    format: str = ""
    extensions: set[str] = set()

    def __init__(self, options: ProcessorOptions | None = None) -> None:
        self.options = options or ProcessorOptions()

    @abstractmethod
    def extract(self, source: Path) -> ExtractedDocument:
        """Extract scannable text units."""

    @abstractmethod
    def redact(
        self,
        source: Path,
        destination: Path,
        items: list[RedactionItem],
        style: RedactionStyle,
    ) -> RedactionOutcome:
        """Write a sanitized copy of ``source`` to ``destination``."""

    def read_metadata(self, source: Path) -> DocumentMetadata:
        return DocumentMetadata()

    def inspect_hidden(self, source: Path) -> list[HiddenContentFinding]:
        return []

    def redact_regions(
        self,
        source: Path,
        destination: Path,
        regions: list[tuple[int, tuple[float, float, float, float]]],
        style: RedactionStyle,
    ) -> RedactionOutcome:
        raise NotImplementedError(f"{self.format} does not support manual regions")

    def supports_ocr(self) -> bool:
        return False

    def page_count(self, source: Path) -> int:
        return 1

    def validate(self, source: Path) -> list[str]:
        """Cheap structural validation; raises DocumentError on hard failures."""
        warnings: list[str] = []
        size = source.stat().st_size
        if size == 0:
            from maskmydocs.errors import DocumentError

            raise DocumentError(f"{source.name} is empty")
        if size > self.options.max_file_size_mb * 1024 * 1024:
            from maskmydocs.errors import DocumentError

            raise DocumentError(
                f"{source.name} exceeds the {self.options.max_file_size_mb} MB limit"
            )
        return warnings

    def _occlusion_style_note(self, style: RedactionStyle) -> str | None:
        if style in {RedactionStyle.BLUR, RedactionStyle.PIXELATE}:
            return (
                f"{style.value} is a visual obfuscation, not guaranteed removal; "
                "black box removal is stronger."
            )
        return None


def finding(kind: str, detail: str, page: int | None = None, risk: str = "warning") -> HiddenContentFinding:
    return HiddenContentFinding(kind=kind, detail=detail, page=page, risk=risk)  # type: ignore[arg-type]


def detection_dict(detection: Detection) -> dict[str, Any]:
    return detection.public_dict()
