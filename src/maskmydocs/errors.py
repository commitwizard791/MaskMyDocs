"""Exception hierarchy for MaskMyDocs."""

from __future__ import annotations


class MaskMyDocsError(Exception):
    """Base class for all MaskMyDocs errors."""


class UnsupportedFormatError(MaskMyDocsError):
    """Raised when a document extension has no registered processor."""


class DocumentError(MaskMyDocsError):
    """Raised when a document cannot be parsed, validated or written."""


class OcrUnavailableError(MaskMyDocsError):
    """Raised when OCR is requested but no OCR backend is installed."""


class DetectionError(MaskMyDocsError):
    """Raised for detector configuration problems (bad rule files, plugins)."""


class VerificationError(MaskMyDocsError):
    """Raised when an output document cannot be re-read for verification."""


class PolicyError(MaskMyDocsError):
    """Raised for invalid privacy policies."""


class VaultError(MaskMyDocsError):
    """Raised for pseudonymization vault problems."""
