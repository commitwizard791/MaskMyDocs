"""Document fingerprinting and non-sensitive document info."""

from __future__ import annotations

import hashlib
from pathlib import Path

from maskmydocs.models.document import ExtractedDocument
from maskmydocs.models.results import DocumentInfo
from maskmydocs.processors.base import DocumentProcessor


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def build_document_info(
    path: Path,
    processor: DocumentProcessor,
    extraction: ExtractedDocument | None = None,
) -> DocumentInfo:
    page_count = extraction.page_count if extraction else processor.page_count(path)
    return DocumentInfo(
        filename=path.name,
        format=processor.format,
        size_bytes=path.stat().st_size,
        page_count=page_count,
        sha256=sha256_file(path),
        text_source=extraction.text_source if extraction else "native",
        ocr_used=bool(extraction.ocr_used) if extraction else False,
    )
