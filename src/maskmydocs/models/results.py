"""Result, report and verification models returned to callers."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, Field

from maskmydocs.models.entities import Detection, EntityType, RedactionStyle


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


class DocumentInfo(BaseModel):
    """Non-sensitive document facts."""

    filename: str
    format: str
    size_bytes: int
    page_count: int = 1
    sha256: str
    text_source: str = "native"
    ocr_used: bool = False


class MetadataEntry(BaseModel):
    key: str
    present: bool
    preview: str | None = None
    risk: Literal["low", "medium", "high"] = "low"
    recommendation: str | None = None


class MetadataReport(BaseModel):
    inspected: bool = False
    sanitized: bool = False
    entries: list[MetadataEntry] = Field(default_factory=list)
    unsupported: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)

    @property
    def risk_entries(self) -> list[MetadataEntry]:
        return [entry for entry in self.entries if entry.present and entry.risk != "low"]


class HiddenContentFinding(BaseModel):
    kind: str
    detail: str
    page: int | None = None
    risk: Literal["info", "warning", "high"] = "warning"
    actionable: bool = True


class AssessmentCheck(BaseModel):
    name: str
    status: Literal[
        "passed",
        "failed",
        "warning",
        "not_applicable",
        "incomplete",
        "manual_review",
        "unsupported",
    ]
    detail: str = ""


class PrivacyAssessment(BaseModel):
    readiness: Literal["ready", "review_required", "incomplete"] = "review_required"
    score: int | None = None
    score_methodology: str | None = Field(
        default=(
            "score = round(100 * passed_checks / applicable_checks). It measures "
            "sanitization checks only and never the completeness of detection."
        )
    )
    checks: list[AssessmentCheck] = Field(default_factory=list)


class ScanResult(BaseModel):
    document: DocumentInfo
    scan_status: Literal["completed", "partial", "failed"] = "completed"
    privacy: PrivacyAssessment = Field(default_factory=PrivacyAssessment)
    detections: list[Detection] = Field(default_factory=list)
    counts_by_type: dict[str, int] = Field(default_factory=dict)
    metadata: MetadataReport = Field(default_factory=MetadataReport)
    hidden_content: list[HiddenContentFinding] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    review_required: int = 0
    text_source: str = "native"

    def public_detections(self) -> list[dict[str, Any]]:
        return [detection.public_dict() for detection in self.detections]

    def to_public_dict(self) -> dict[str, Any]:
        """JSON-safe scan summary with no original sensitive values."""
        return {
            "document": self.document.model_dump(),
            "scan_status": self.scan_status,
            "text_source": self.text_source,
            "privacy": self.privacy.model_dump(),
            "counts_by_type": self.counts_by_type,
            "review_required": self.review_required,
            "metadata": self.metadata.model_dump(),
            "hidden_content": [finding.model_dump() for finding in self.hidden_content],
            "warnings": self.warnings,
            "detections": self.public_detections(),
        }


class VerificationStatus(str, Enum):
    PASSED = "passed"
    FAILED = "failed"
    INCOMPLETE = "incomplete"
    MANUAL_REVIEW = "manual_review"
    UNSUPPORTED = "unsupported"


class VerificationCheck(BaseModel):
    name: str
    status: str
    detail: str = ""


class VerificationReport(BaseModel):
    document: DocumentInfo
    source_document: str | None = None
    checks: list[VerificationCheck] = Field(default_factory=list)
    status: str = "incomplete"
    manual_review_required: bool = False
    residual_entities: int = 0
    unsupported: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    verified_at: str = Field(default_factory=_now)

    def check(self, name: str) -> VerificationCheck | None:
        return next((item for item in self.checks if item.name == name), None)


class PrivacyPassport(BaseModel):
    """Machine-readable sanitization record. Never contains source values."""

    document: str
    generated_at: str = Field(default_factory=_now)
    tool: str = "MaskMyDocs"
    tool_version: str = "0.9.0"
    source_document: str | None = None
    scan_status: str = "completed"
    entities_detected: int = 0
    entities_redacted: int = 0
    counts_by_type: dict[str, int] = Field(default_factory=dict)
    metadata_inspected: bool = False
    metadata_sanitized: bool = False
    hidden_content_inspected: bool = False
    verification_status: str = "incomplete"
    manual_review_required: bool = False
    redaction_styles: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    checks: list[VerificationCheck] = Field(default_factory=list)
    privacy_score: int | None = None
    score_methodology: str | None = None
    disclaimer: str = (
        "Automated detection and verification reduce but cannot eliminate the risk of "
        "remaining sensitive information. Review the document before sharing it."
    )


class RedactionResult(BaseModel):
    output_path: str
    document: DocumentInfo
    style: RedactionStyle = RedactionStyle.BLACK_BOX
    entities_redacted: int = 0
    detections: list[Detection] = Field(default_factory=list)
    operations: list[dict[str, Any]] = Field(default_factory=list)
    passport: PrivacyPassport | None = None
    verification: VerificationReport | None = None
    warnings: list[str] = Field(default_factory=list)

    def to_public_dict(self) -> dict[str, Any]:
        return {
            "output": self.output_path,
            "document": self.document.model_dump(),
            "style": self.style.value,
            "entities_redacted": self.entities_redacted,
            "verification": self.verification.model_dump() if self.verification else None,
            "passport": self.passport.model_dump() if self.passport else None,
            "warnings": self.warnings,
            "detections": [detection.public_dict() for detection in self.detections],
        }


class RiskReport(BaseModel):
    """Output of the Privacy Risk Inspector."""

    document: DocumentInfo
    inspected_at: str = Field(default_factory=_now)
    detections: list[Detection] = Field(default_factory=list)
    counts_by_type: dict[str, int] = Field(default_factory=dict)
    metadata: MetadataReport = Field(default_factory=MetadataReport)
    hidden_content: list[HiddenContentFinding] = Field(default_factory=list)
    qr_codes: list[dict[str, Any]] = Field(default_factory=list)
    assessment: PrivacyAssessment = Field(default_factory=PrivacyAssessment)
    warnings: list[str] = Field(default_factory=list)
    risk_level: Literal["low", "medium", "high"] = "medium"

    def to_public_dict(self) -> dict[str, Any]:
        return {
            "document": self.document.model_dump(),
            "inspected_at": self.inspected_at,
            "risk_level": self.risk_level,
            "counts_by_type": self.counts_by_type,
            "metadata": self.metadata.model_dump(),
            "hidden_content": [finding.model_dump() for finding in self.hidden_content],
            "qr_codes": self.qr_codes,
            "assessment": self.assessment.model_dump(),
            "warnings": self.warnings,
            "detections": [detection.public_dict() for detection in self.detections],
        }


class BatchItem(BaseModel):
    source: str
    status: Literal["completed", "failed", "skipped"] = "completed"
    output: str | None = None
    entities: int = 0
    error: str | None = None
    verification_status: str | None = None


class BatchResult(BaseModel):
    directory: str
    output_directory: str
    items: list[BatchItem] = Field(default_factory=list)
    failures: int = 0
    processed: int = 0

    def model_post_init(self, __context: Any) -> None:  # pragma: no cover - simple aggregation
        self.failures = sum(1 for item in self.items if item.status == "failed")
        self.processed = sum(1 for item in self.items if item.status == "completed")


class PolicyApplication(BaseModel):
    policy: str
    style: RedactionStyle
    selected: list[EntityType] = Field(default_factory=list)
    preserved: list[EntityType] = Field(default_factory=list)
    review: list[EntityType] = Field(default_factory=list)
