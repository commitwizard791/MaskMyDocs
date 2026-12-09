"""Indian PII recognizers built on regex candidates plus validators."""

from __future__ import annotations

import re

from maskmydocs.detectors.base import BaseDetector, DetectionBuilder
from maskmydocs.detectors.india import validators as v
from maskmydocs.models.document import TextUnit
from maskmydocs.models.entities import Confidence, EntityType

# Boundaries keep 12-digit Aadhaar numbers from producing spurious PAN/mobile hits
# and stop matches inside longer alphanumeric runs.
_NUM = r"(?<![0-9])"
_NUM_END = r"(?![0-9])"
_WORD = r"(?<![A-Z0-9])"
_WORD_END = r"(?![A-Z0-9])"

AADHAAR_RE = re.compile(_NUM + r"([2-9]\d{3}[ -]?\d{4}[ -]?\d{4})" + _NUM_END)
PAN_RE = re.compile(_WORD + r"([A-Z]{3}[ABCFGHLJPTK][A-Z]\d{4}[A-Z])" + _WORD_END)
IFSC_RE = re.compile(_WORD + r"([A-Z]{4}0[A-Z0-9]{6})" + _WORD_END)
UPI_RE = re.compile(
    r"(?<![\w.+-])([A-Za-z0-9][A-Za-z0-9._-]{1,255}@[A-Za-z][A-Za-z0-9]{1,30})(?![\w.-])"
)
GSTIN_RE = re.compile(_WORD + r"(\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z])" + _WORD_END)
VOTER_RE = re.compile(_WORD + r"([A-Z]{3}\d{7})" + _WORD_END)
PASSPORT_RE = re.compile(_WORD + r"([A-Z]\d{7})" + _WORD_END)
DL_RE = re.compile(
    _WORD + r"([A-Z]{2}[- ]?\d{2}[- ]?\d{4}[- ]?\d{7}|[A-Z]{2}[- ]?\d{13})" + _WORD_END
)
VEHICLE_RE = re.compile(
    _WORD + r"([A-Z]{2}[- ]?\d{1,2}[- ]?[A-Z]{1,3}[- ]?\d{4})" + _WORD_END
)
MOBILE_RE = re.compile(r"(?<![\d])((?:\+?91[\s-]?)?[6-9](?:[\s-]?\d){9})(?!\d)")
PINCODE_RE = re.compile(r"(?<!\d)([1-9]\d{5})(?!\d)")
BANK_ACCOUNT_RE = re.compile(r"(?<!\d)(\d{9,18})(?!\d)")

_BANK_CONTEXT = re.compile(
    r"(?:a/?c|account|acct|acc\.?|bank\s+account|savings|current\s+account)"
    r"[^0-9\n]{0,30}$",
    re.IGNORECASE,
)
_PIN_CONTEXT = re.compile(r"(?:pin\s*code|pincode|postal\s+code|zip\s*code)[^0-9\n]{0,20}$", re.IGNORECASE)


class IndiaDetector(BaseDetector):
    """Detector for Indian identity, contact and financial identifiers."""

    name = "india_pii_pack"
    method = "regex+validator"
    entities = {
        EntityType.AADHAAR,
        EntityType.PAN,
        EntityType.IFSC,
        EntityType.UPI_ID,
        EntityType.GSTIN,
        EntityType.VOTER_ID,
        EntityType.IN_PASSPORT,
        EntityType.DRIVING_LICENCE,
        EntityType.VEHICLE_REG,
        EntityType.IN_MOBILE,
        EntityType.IN_PINCODE,
        EntityType.IN_BANK_ACCOUNT,
    }

    def analyze(self, unit: TextUnit, *, builder: DetectionBuilder) -> list:
        text = unit.text
        found = []

        for match in AADHAAR_RE.finditer(text):
            value = match.group(1)
            confirmed = v.validate_aadhaar(value)
            found.append(
                builder.make(
                    unit,
                    EntityType.AADHAAR,
                    value,
                    match.start(1),
                    match.end(1),
                    rule="aadhaar_verhoeff",
                    confidence=Confidence.HIGH if confirmed else Confidence.MEDIUM,
                    review_required=not confirmed,
                    context="checksum verified" if confirmed else "format only; checksum failed",
                    label="Aadhaar (candidate)" if not confirmed else "Aadhaar",
                )
            )

        for match in PAN_RE.finditer(text):
            value = match.group(1)
            valid = v.validate_pan(value)
            found.append(
                builder.make(
                    unit,
                    EntityType.PAN,
                    value,
                    match.start(1),
                    match.end(1),
                    rule="pan_format",
                    confidence=Confidence.HIGH if valid else Confidence.MEDIUM,
                    review_required=False,
                    context=v.pan_entity_kind(value),
                )
            )

        for match in GSTIN_RE.finditer(text):
            value = match.group(1)
            valid = v.validate_gstin(value)
            found.append(
                builder.make(
                    unit,
                    EntityType.GSTIN,
                    value,
                    match.start(1),
                    match.end(1),
                    rule="gstin_checksum",
                    confidence=Confidence.HIGH if valid else Confidence.MEDIUM,
                    review_required=not valid,
                    context="checksum verified" if valid else "checksum failed",
                )
            )

        for match in IFSC_RE.finditer(text):
            value = match.group(1)
            found.append(
                builder.make(
                    unit,
                    EntityType.IFSC,
                    value,
                    match.start(1),
                    match.end(1),
                    rule="ifsc_format",
                    confidence=Confidence.HIGH,
                    review_required=False,
                )
            )

        for match in UPI_RE.finditer(text):
            value = match.group(1)
            if not v.validate_upi_id(value):
                continue
            found.append(
                builder.make(
                    unit,
                    EntityType.UPI_ID,
                    value,
                    match.start(1),
                    match.end(1),
                    rule="upi_handle",
                    confidence=Confidence.HIGH,
                    review_required=False,
                )
            )

        for match in VOTER_RE.finditer(text):
            value = match.group(1)
            found.append(
                builder.make(
                    unit,
                    EntityType.VOTER_ID,
                    value,
                    match.start(1),
                    match.end(1),
                    rule="epic_format",
                    confidence=Confidence.MEDIUM,
                    review_required=True,
                )
            )

        for match in DL_RE.finditer(text):
            value = match.group(1)
            if not v.validate_driving_licence(value):
                continue
            found.append(
                builder.make(
                    unit,
                    EntityType.DRIVING_LICENCE,
                    value,
                    match.start(1),
                    match.end(1),
                    rule="driving_licence_format",
                    confidence=Confidence.MEDIUM,
                    review_required=True,
                )
            )

        for match in VEHICLE_RE.finditer(text):
            value = match.group(1)
            if not v.validate_vehicle_registration(value):
                continue
            found.append(
                builder.make(
                    unit,
                    EntityType.VEHICLE_REG,
                    value,
                    match.start(1),
                    match.end(1),
                    rule="vehicle_registration",
                    confidence=Confidence.LOW,
                    review_required=True,
                )
            )

        for match in PASSPORT_RE.finditer(text):
            value = match.group(1)
            # A single letter + 7 digits inside a longer token is not a passport.
            if not v.validate_indian_passport(value):
                continue
            found.append(
                builder.make(
                    unit,
                    EntityType.IN_PASSPORT,
                    value,
                    match.start(1),
                    match.end(1),
                    rule="indian_passport_format",
                    confidence=Confidence.MEDIUM,
                    review_required=True,
                )
            )

        for match in MOBILE_RE.finditer(text):
            value = match.group(1)
            if not v.validate_indian_mobile(value):
                continue
            found.append(
                builder.make(
                    unit,
                    EntityType.IN_MOBILE,
                    value,
                    match.start(1),
                    match.end(1),
                    rule="indian_mobile",
                    confidence=Confidence.HIGH,
                    review_required=False,
                )
            )

        for match in PINCODE_RE.finditer(text):
            value = match.group(1)
            prefix = text[max(0, match.start(1) - 24) : match.start(1)]
            if not _PIN_CONTEXT.search(prefix):
                continue
            found.append(
                builder.make(
                    unit,
                    EntityType.IN_PINCODE,
                    value,
                    match.start(1),
                    match.end(1),
                    rule="indian_pincode_context",
                    confidence=Confidence.MEDIUM,
                    review_required=False,
                )
            )

        for match in BANK_ACCOUNT_RE.finditer(text):
            value = match.group(1)
            prefix = text[max(0, match.start(1) - 40) : match.start(1)]
            if not _BANK_CONTEXT.search(prefix):
                continue
            # Skip values that are already an Indian mobile number pattern.
            if len(value) == 10 and value[0] in "6789":
                continue
            found.append(
                builder.make(
                    unit,
                    EntityType.IN_BANK_ACCOUNT,
                    value,
                    match.start(1),
                    match.end(1),
                    rule="bank_account_context",
                    confidence=Confidence.MEDIUM,
                    review_required=True,
                )
            )

        return found
