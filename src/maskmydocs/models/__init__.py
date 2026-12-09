"""Pydantic and dataclass models used across MaskMyDocs."""

from maskmydocs.models.document import (
    DocumentMetadata,
    ExtractedDocument,
    RedactionOperation,
    TextUnit,
)
from maskmydocs.models.entities import (
    ENTITY_GROUPS,
    Confidence,
    Detection,
    EntityType,
    RedactionStyle,
    resolve_entity_selection,
)
from maskmydocs.models.policy import Policy, PolicyRule
from maskmydocs.models.results import (
    DocumentInfo,
    HiddenContentFinding,
    MetadataReport,
    PrivacyAssessment,
    PrivacyPassport,
    RedactionResult,
    RiskReport,
    ScanResult,
    VerificationCheck,
    VerificationReport,
)

__all__ = [
    "Confidence",
    "Detection",
    "DocumentInfo",
    "DocumentMetadata",
    "ENTITY_GROUPS",
    "EntityType",
    "ExtractedDocument",
    "HiddenContentFinding",
    "MetadataReport",
    "Policy",
    "PolicyRule",
    "PrivacyAssessment",
    "PrivacyPassport",
    "RedactionOperation",
    "RedactionResult",
    "RedactionStyle",
    "RiskReport",
    "ScanResult",
    "TextUnit",
    "VerificationCheck",
    "VerificationReport",
    "resolve_entity_selection",
]
