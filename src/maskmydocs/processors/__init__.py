"""Processor registry: extension -> processor instance."""

from __future__ import annotations

from pathlib import Path

from maskmydocs.errors import UnsupportedFormatError
from maskmydocs.processors.base import DocumentProcessor, ProcessorOptions
from maskmydocs.processors.docx import DocxProcessor
from maskmydocs.processors.image import ImageProcessor
from maskmydocs.processors.pdf import PdfProcessor
from maskmydocs.processors.spreadsheet import CsvProcessor, XlsxProcessor
from maskmydocs.processors.text import TextProcessor

PROCESSOR_CLASSES: tuple[type[DocumentProcessor], ...] = (
    PdfProcessor,
    ImageProcessor,
    DocxProcessor,
    TextProcessor,
    CsvProcessor,
    XlsxProcessor,
)

SUPPORTED_EXTENSIONS: set[str] = {
    extension for cls in PROCESSOR_CLASSES for extension in cls.extensions
}


def build_processors(options: ProcessorOptions | None = None) -> list[DocumentProcessor]:
    return [cls(options) for cls in PROCESSOR_CLASSES]


def get_processor(path: str | Path, options: ProcessorOptions | None = None) -> DocumentProcessor:
    suffix = Path(path).suffix.lower()
    for cls in PROCESSOR_CLASSES:
        if suffix in cls.extensions:
            return cls(options)
    raise UnsupportedFormatError(
        f"Unsupported document format {suffix or '(none)'}. "
        f"Supported: {', '.join(sorted(SUPPORTED_EXTENSIONS))}"
    )


def extension_supported(path: str | Path) -> bool:
    return Path(path).suffix.lower() in SUPPORTED_EXTENSIONS


__all__ = [
    "PROCESSOR_CLASSES",
    "SUPPORTED_EXTENSIONS",
    "build_processors",
    "extension_supported",
    "get_processor",
]
