"""Document and extraction models shared by processors and detectors."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class TextUnit:
    """A unit of text that is scanned and later redacted independently.

    ``locator`` is processor-specific (page, cell, paragraph index...) and is
    consumed by the matching processor during redaction.
    """

    index: int
    page: int
    text: str
    locator: dict[str, Any] = field(default_factory=dict)
    bbox: tuple[float, float, float, float] | None = None


@dataclass
class ExtractedDocument:
    """Result of parsing a document into scannable text units."""

    path: Path
    format: str
    page_count: int
    units: list[TextUnit]
    text_source: str = "native"
    has_selectable_text: bool = True
    ocr_used: bool = False
    warnings: list[str] = field(default_factory=list)
    ocr_quality: dict[str, Any] = field(default_factory=dict)

    @property
    def text(self) -> str:
        return "\n".join(unit.text for unit in self.units)

    def unit(self, index: int) -> TextUnit | None:
        for unit in self.units:
            if unit.index == index:
                return unit
        return None


@dataclass
class DocumentMetadata:
    """Raw metadata as found in the source document."""

    fields: dict[str, str] = field(default_factory=dict)
    xmp: str | None = None
    custom_properties: dict[str, str] = field(default_factory=dict)
    app_properties: dict[str, str] = field(default_factory=dict)


@dataclass
class RedactionOperation:
    """What the redactor actually did for one detection."""

    detection_id: str
    entity_type: str
    page: int
    applied: bool
    mechanism: str
    note: str | None = None
