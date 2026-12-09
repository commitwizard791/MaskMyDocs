"""Metadata inspection with privacy-safe reporting."""

from __future__ import annotations

from pathlib import Path

from maskmydocs.models.document import DocumentMetadata
from maskmydocs.models.entities import mask_preview
from maskmydocs.models.results import MetadataEntry, MetadataReport
from maskmydocs.processors.base import DocumentProcessor

_KEY_RISK: dict[str, str] = {
    "author": "high",
    "last_modified_by": "high",
    "creator": "medium",
    "producer": "low",
    "company": "medium",
    "manager": "medium",
    "comments": "high",
    "comment": "high",
    "title": "medium",
    "subject": "medium",
    "keywords": "medium",
    "category": "medium",
    # Timestamps are sanitised to a fixed constant by every writer, so their
    # presence in an output file no longer reveals the original workflow.
    "created": "low",
    "modified": "low",
    "creationdate": "low",
    "moddate": "low",
    "last_printed": "low",
    "application": "low",
    "template": "low",
    "format": "low",
    "encryption": "low",
    "page_count": "low",
    "pdf_version": "low",
    "revision": "low",
    "identifier": "medium",
    "description": "medium",
    "exif:gpsinfo": "high",
    "exif:artist": "high",
    "exif:copyright": "medium",
    "exif:imagedescription": "medium",
    "exif:usercomment": "high",
    "exif:make": "medium",
    "exif:model": "medium",
    "exif:software": "low",
    "exif:datetime": "medium",
    "exif:datetimeoriginal": "medium",
    "exif": "medium",
    "gps": "high",
}

_RECOMMENDATIONS = {
    "high": "Remove before sharing; it can identify a person or reveal location/history.",
    "medium": "Review; metadata often reveals authorship or workflow details.",
    "low": "Low risk; removal is optional.",
}


def risk_for_key(key: str) -> str:
    normalized = key.lower().replace(" ", "_")
    if normalized in _KEY_RISK:
        return _KEY_RISK[normalized]
    if normalized.startswith("exif:"):
        return "medium"
    return "medium"


def build_report(metadata: DocumentMetadata, *, inspected: bool = True) -> MetadataReport:
    """Convert raw metadata into a report that never contains full values."""
    entries: list[MetadataEntry] = []
    for key, value in sorted(metadata.fields.items()):
        risk = risk_for_key(key)
        entries.append(
            MetadataEntry(
                key=key,
                present=True,
                preview=mask_preview(str(value)),
                risk=risk,  # type: ignore[arg-type]
                recommendation=_RECOMMENDATIONS[risk],
            )
        )
    for key, value in sorted(metadata.app_properties.items()):
        entries.append(
            MetadataEntry(
                key=key,
                present=True,
                preview=mask_preview(str(value)),
                risk=risk_for_key(key),  # type: ignore[arg-type]
                recommendation=_RECOMMENDATIONS[risk_for_key(key)],
            )
        )
    if metadata.xmp:
        entries.append(
            MetadataEntry(
                key="xmp",
                present=True,
                preview=f"{len(metadata.xmp)} characters of XMP metadata",
                risk="medium",
                recommendation=_RECOMMENDATIONS["medium"],
            )
        )
    warnings: list[str] = []
    return MetadataReport(inspected=inspected, entries=entries, warnings=warnings)


def inspect_document(processor: DocumentProcessor, path: Path) -> MetadataReport:
    try:
        metadata = processor.read_metadata(path)
        return build_report(metadata)
    except Exception as exc:  # unreadable metadata must be reported, not swallowed
        return MetadataReport(
            inspected=True,
            unsupported=[f"{processor.format}: {exc}"],
            warnings=["Metadata could not be read for this format."],
        )


def risky_entries(report: MetadataReport) -> list[MetadataEntry]:
    return [entry for entry in report.entries if entry.present and entry.risk in {"high", "medium"}]


def high_risk_entries(report: MetadataReport) -> list[MetadataEntry]:
    return [entry for entry in report.entries if entry.present and entry.risk == "high"]
