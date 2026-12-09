"""MaskMyDocs — offline-first document privacy toolkit.

Public entry point::

    from maskmydocs import MaskMyDocs

    scanner = MaskMyDocs()
    result = scanner.scan("document.pdf")
    scanner.redact("document.pdf", "output.pdf", entities=["EMAIL", "PHONE", "PAN"])

Detection is advisory. Always review detections before sharing a sanitized
document; no automated scanner can guarantee that every sensitive value was
found.
"""

from __future__ import annotations

from maskmydocs.core.pipeline import MaskMyDocs
from maskmydocs.errors import (
    DocumentError,
    MaskMyDocsError,
    OcrUnavailableError,
    UnsupportedFormatError,
    VerificationError,
)
from maskmydocs.models.entities import Confidence, Detection, EntityType, RedactionStyle
from maskmydocs.models.policy import Policy, PolicyRule
from maskmydocs.models.results import (
    MetadataReport,
    PrivacyPassport,
    RedactionResult,
    RiskReport,
    ScanResult,
    VerificationReport,
)

__version__ = "0.9.0"

__all__ = [
    "Confidence",
    "Detection",
    "DocumentError",
    "EntityType",
    "MaskMyDocs",
    "MaskMyDocsError",
    "MetadataReport",
    "OcrUnavailableError",
    "Policy",
    "PolicyRule",
    "PrivacyPassport",
    "RedactionResult",
    "RedactionStyle",
    "RiskReport",
    "ScanResult",
    "UnsupportedFormatError",
    "VerificationError",
    "VerificationReport",
    "__version__",
]
