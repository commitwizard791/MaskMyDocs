"""Core entity, confidence and detection models."""

from __future__ import annotations

from enum import Enum
from typing import Any
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field


class EntityType(str, Enum):
    """Entity categories detected by the engine."""

    # General PII
    PERSON = "PERSON"
    EMAIL = "EMAIL"
    PHONE = "PHONE"
    ADDRESS = "ADDRESS"
    DATE_OF_BIRTH = "DATE_OF_BIRTH"
    POSTAL_CODE = "POSTAL_CODE"
    GOVERNMENT_ID = "GOVERNMENT_ID"
    PASSPORT = "PASSPORT"
    BANK_ACCOUNT = "BANK_ACCOUNT"
    CREDIT_CARD = "CREDIT_CARD"
    IP_ADDRESS = "IP_ADDRESS"
    USERNAME = "USERNAME"
    URL = "URL"
    ORGANIZATION = "ORGANIZATION"
    OTP = "OTP"
    SSN = "SSN"
    IBAN = "IBAN"

    # India-specific pack
    AADHAAR = "AADHAAR"
    PAN = "PAN"
    IN_MOBILE = "IN_MOBILE"
    IFSC = "IFSC"
    UPI_ID = "UPI_ID"
    GSTIN = "GSTIN"
    VOTER_ID = "VOTER_ID"
    IN_PASSPORT = "IN_PASSPORT"
    DRIVING_LICENCE = "DRIVING_LICENCE"
    VEHICLE_REG = "VEHICLE_REG"
    IN_BANK_ACCOUNT = "IN_BANK_ACCOUNT"
    IN_PINCODE = "IN_PINCODE"

    # Open extension point
    CUSTOM = "CUSTOM"


ENTITY_GROUPS: dict[str, set[EntityType]] = {
    "contact": {
        EntityType.EMAIL,
        EntityType.PHONE,
        EntityType.IN_MOBILE,
        EntityType.ADDRESS,
        EntityType.URL,
        EntityType.USERNAME,
    },
    "identity": {
        EntityType.PERSON,
        EntityType.DATE_OF_BIRTH,
        EntityType.GOVERNMENT_ID,
        EntityType.PASSPORT,
        EntityType.SSN,
        EntityType.USERNAME,
    },
    "financial": {
        EntityType.CREDIT_CARD,
        EntityType.BANK_ACCOUNT,
        EntityType.IBAN,
        EntityType.UPI_ID,
        EntityType.IFSC,
        EntityType.IN_BANK_ACCOUNT,
    },
    "india": {
        EntityType.AADHAAR,
        EntityType.PAN,
        EntityType.IN_MOBILE,
        EntityType.IFSC,
        EntityType.UPI_ID,
        EntityType.GSTIN,
        EntityType.VOTER_ID,
        EntityType.IN_PASSPORT,
        EntityType.DRIVING_LICENCE,
        EntityType.VEHICLE_REG,
        EntityType.IN_BANK_ACCOUNT,
        EntityType.IN_PINCODE,
    },
}

ENTITY_GROUPS["all"] = set(EntityType)


def resolve_entity_selection(entities: list[str] | None) -> set[EntityType]:
    """Resolve a user-facing selection.

    Accepts entity names (``"email"``), group names (``"contact"``, ``"india"``)
    or ``None`` meaning "every supported entity".
    """
    if entities is None:
        return set(EntityType)

    selected: set[EntityType] = set()
    unknown: list[str] = []
    for raw in entities:
        token = str(raw).strip()
        if not token:
            continue
        if token.lower() in ENTITY_GROUPS:
            selected |= ENTITY_GROUPS[token.lower()]
            continue
        try:
            selected.add(EntityType(token.upper()))
        except ValueError:
            unknown.append(token)
    if unknown:
        raise ValueError(
            f"Unknown entity selection: {', '.join(sorted(unknown))}. "
            "Use entity names such as EMAIL or groups such as contact/identity/financial/india."
        )
    return selected or set(EntityType)


class Confidence(str, Enum):
    """Review-oriented confidence classes.

    These are *not* calibrated probabilities. They communicate how much manual
    review a detection deserves.
    """

    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    REVIEW = "review"


CONFIDENCE_ORDER: dict[Confidence, int] = {
    Confidence.REVIEW: 0,
    Confidence.LOW: 1,
    Confidence.MEDIUM: 2,
    Confidence.HIGH: 3,
}


class RedactionStyle(str, Enum):
    """How a detected value is replaced in the output document."""

    BLACK_BOX = "black_box"
    REMOVE = "remove"
    PARTIAL_MASK = "partial_mask"
    LABEL = "label"
    PSEUDONYM = "pseudonym"
    BLUR = "blur"
    PIXELATE = "pixelate"


def mask_preview(value: str) -> str:
    """Return a non-reversible preview that never contains the full value."""
    if len(value) <= 4:
        return "*" * len(value)
    if "@" in value:
        local, _, domain = value.partition("@")
        tld = domain.rsplit(".", 1)[-1] if "." in domain else ""
        return f"{local[:1]}***@***{'.' + tld if tld else ''}"
    keep = 2 if len(value) > 8 else 1
    return f"{'*' * (len(value) - keep - 2)}{value[-2:]}" if len(value) > keep + 2 else "*" * len(value)


class Detection(BaseModel):
    """A single detected sensitive span.

    ``value`` is the sensitive original and is never serialized into reports by
    default; use :meth:`public_dict` for safe output.
    """

    model_config = ConfigDict(use_enum_values=False)

    id: str = Field(default_factory=lambda: uuid4().hex[:12])
    entity_type: EntityType
    value: str
    page: int = 1
    start: int | None = None
    end: int | None = None
    bbox: tuple[float, float, float, float] | None = None
    method: str = "regex"
    rule: str = ""
    confidence: Confidence = Confidence.MEDIUM
    review_required: bool = False
    unit: int = 0
    label: str | None = None
    context: str | None = Field(default=None, exclude=True)

    def masked_value(self) -> str:
        return mask_preview(self.value)

    def public_dict(self) -> dict[str, Any]:
        """Serializable representation with no original sensitive value."""
        data: dict[str, Any] = {
            "id": self.id,
            "entity_type": self.entity_type.value,
            "masked_value": self.masked_value(),
            "page": self.page,
            "confidence": self.confidence.value,
            "method": self.method,
            "rule": self.rule,
            "review_required": self.review_required,
            "bbox": list(self.bbox) if self.bbox else None,
            "label": self.label,
            "suggested_action": self.suggested_action(),
        }
        return data

    def suggested_action(self) -> str:
        if self.entity_type in {
            EntityType.AADHAAR,
            EntityType.PAN,
            EntityType.IN_PASSPORT,
            EntityType.PASSPORT,
            EntityType.CREDIT_CARD,
            EntityType.BANK_ACCOUNT,
            EntityType.IN_BANK_ACCOUNT,
            EntityType.IFSC,
            EntityType.UPI_ID,
            EntityType.SSN,
        }:
            return "redact"
        if self.review_required or self.confidence == Confidence.REVIEW:
            return "review"
        return "redact"

    def overlaps(self, other: Detection) -> bool:
        if self.unit != other.unit:
            return False
        if self.start is None or other.start is None or self.end is None or other.end is None:
            return self.value == other.value
        return self.start < other.end and other.start < self.end
