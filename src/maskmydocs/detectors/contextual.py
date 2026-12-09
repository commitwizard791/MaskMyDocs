"""Context-aware detection: keyword gating, confidence adjustment, dedupe.

A six-digit number next to "GSTIN" should not be treated the same as a six-digit
invoice number, and a PAN-shaped token in a code block is probably not a PAN.
This module encodes those heuristics.
"""

from __future__ import annotations

import re

from maskmydocs.detectors.base import DetectionBuilder
from maskmydocs.models.document import TextUnit
from maskmydocs.models.entities import (
    CONFIDENCE_ORDER,
    Confidence,
    Detection,
    EntityType,
)

OTP_RE = re.compile(r"(?<!\d)(\d{4,8})(?!\d)")
OTP_CONTEXT = re.compile(
    r"(?:otp|o\.t\.p|one[-\s]?time\s+password|verification\s+code|security\s+code)"
    r"[^0-9\n]{0,24}$",
    re.IGNORECASE,
)

# Entity-specific context keywords. A hit with a nearby keyword is promoted one
# confidence step; a strong identifier hit with hostile context (e.g. inside a
# sample/code block) is demoted.
ENTITY_KEYWORDS: dict[EntityType, tuple[str, ...]] = {
    EntityType.AADHAAR: ("aadhaar", "aadhar", "uid", "unique identification"),
    EntityType.PAN: ("pan", "permanent account number", "income tax"),
    EntityType.IN_MOBILE: ("mobile", "phone", "contact", "cell", "whatsapp"),
    EntityType.IFSC: ("ifsc", "branch", "bank"),
    EntityType.UPI_ID: ("upi", "vpa", "pay to", "payment"),
    EntityType.GSTIN: ("gstin", "gst", "tax invoice"),
    EntityType.IN_PASSPORT: ("passport",),
    EntityType.VOTER_ID: ("voter", "epic", "election"),
    EntityType.DRIVING_LICENCE: ("driving", "licence", "license", "dl no"),
    EntityType.VEHICLE_REG: ("vehicle", "registration", "number plate", "car"),
    EntityType.IN_PINCODE: ("pin", "pincode", "postal", "zip"),
    EntityType.DATE_OF_BIRTH: ("dob", "birth", "born"),
    EntityType.BANK_ACCOUNT: ("account", "a/c", "acct"),
    EntityType.IN_BANK_ACCOUNT: ("account", "a/c", "acct"),
    EntityType.CREDIT_CARD: ("card", "visa", "mastercard", "debit", "credit"),
    EntityType.EMAIL: ("email", "e-mail", "mail"),
    EntityType.ADDRESS: ("address", "residence", "address:"),
}

_SAMPLE_CONTEXT = re.compile(
    r"(?:example|sample|dummy|test\s+data|placeholder|redacted|xxxx+)\s*[:\-]?\s*$",
    re.IGNORECASE,
)


def _window(text: str, start: int, before: int = 40, after: int = 20) -> str:
    return text[max(0, start - before) : min(len(text), start + after)]


def contextual_candidates(unit: TextUnit, builder: DetectionBuilder) -> list[Detection]:
    """Add detections that only exist because of surrounding context."""
    found: list[Detection] = []
    text = unit.text

    for match in OTP_RE.finditer(text):
        prefix = text[max(0, match.start(1) - 40) : match.start(1)]
        if not OTP_CONTEXT.search(prefix):
            continue
        found.append(
            builder.make(
                unit,
                EntityType.OTP,
                match.group(1),
                match.start(1),
                match.end(1),
                rule="otp_context",
                confidence=Confidence.MEDIUM,
                review_required=True,
                method="contextual",
            )
        )
    return found


def _promote(confidence: Confidence) -> Confidence:
    order = [Confidence.REVIEW, Confidence.LOW, Confidence.MEDIUM, Confidence.HIGH]
    index = min(order.index(confidence) + 1, len(order) - 1)
    return order[index]


def _demote(confidence: Confidence) -> Confidence:
    order = [Confidence.REVIEW, Confidence.LOW, Confidence.MEDIUM, Confidence.HIGH]
    index = max(order.index(confidence) - 1, 0)
    return order[index]


def adjust(detections: list[Detection], unit: TextUnit | None = None) -> list[Detection]:
    """Adjust confidence using nearby keywords and sample-data markers."""
    text = unit.text if unit is not None else None
    for detection in detections:
        if text is not None and detection.start is not None:
            window = _window(text, detection.start)
        elif detection.context:
            window = detection.context
        else:
            window = ""
        lowered = window.lower()

        keywords = ENTITY_KEYWORDS.get(detection.entity_type, ())
        # A failed checksum is a hard signal: nearby labels must not promote it.
        failed_validation = "checksum failed" in (detection.context or "")
        if keywords and any(keyword in lowered for keyword in keywords) and not failed_validation:
            detection.confidence = _promote(detection.confidence)

        if detection.start is not None and text is not None:
            prefix = text[max(0, detection.start - 32) : detection.start]
            if _SAMPLE_CONTEXT.search(prefix):
                detection.confidence = _demote(detection.confidence)
                detection.review_required = True
    return detections


_SPECIFICITY: dict[EntityType, int] = {
    EntityType.AADHAAR: 6,
    EntityType.GSTIN: 6,
    EntityType.PAN: 6,
    EntityType.IFSC: 6,
    EntityType.UPI_ID: 6,
    EntityType.CREDIT_CARD: 6,
    EntityType.IN_PASSPORT: 5,
    EntityType.VOTER_ID: 5,
    EntityType.DRIVING_LICENCE: 5,
    EntityType.IN_BANK_ACCOUNT: 5,
    EntityType.IN_MOBILE: 5,
    EntityType.SSN: 5,
    EntityType.IBAN: 5,
    EntityType.IN_PINCODE: 4,
    EntityType.EMAIL: 4,
    EntityType.OTP: 4,
    EntityType.PHONE: 2,
    EntityType.BANK_ACCOUNT: 2,
    EntityType.PERSON: 2,
    EntityType.ADDRESS: 1,
    EntityType.ORGANIZATION: 1,
}


def _strength(detection: Detection) -> tuple[int, int, int]:
    return (
        CONFIDENCE_ORDER[detection.confidence],
        _SPECIFICITY.get(detection.entity_type, 3),
        len(detection.value),
    )


def _merge_key(detection: Detection) -> tuple[str, int, str]:
    return (detection.entity_type.value, detection.unit, detection.value)


def dedupe(detections: list[Detection]) -> list[Detection]:
    """Drop exact duplicates and overlapping lower-confidence detections."""
    best: dict[tuple[str, int, str], Detection] = {}
    for detection in detections:
        key = _merge_key(detection)
        current = best.get(key)
        if current is None or CONFIDENCE_ORDER[detection.confidence] > CONFIDENCE_ORDER[
            current.confidence
        ]:
            best[key] = detection

    ordered = sorted(
        best.values(),
        key=lambda item: (item.unit, item.start if item.start is not None else -1),
    )

    kept: list[Detection] = []
    for detection in ordered:
        conflict = next((other for other in kept if other.overlaps(detection)), None)
        if conflict is None:
            kept.append(detection)
            continue
        # Same span, different label: prefer the more specific / higher-confidence one.
        if _strength(detection) > _strength(conflict):
            kept.remove(conflict)
            kept.append(detection)
    return kept


class ContextualDetector:
    """Adapter allowing contextual candidates to run in the detector pipeline."""

    name = "contextual"
    method = "contextual"
    entities = {EntityType.OTP}

    def analyze_all(self, units: list[TextUnit]) -> list[Detection]:
        builder = DetectionBuilder()
        detections: list[Detection] = []
        for unit in units:
            if not unit.text:
                continue
            detections.extend(contextual_candidates(unit, builder))
        return detections
