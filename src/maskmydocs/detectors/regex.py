"""General-purpose regex recognizers (email, phone, cards, IPs, dates...)."""

from __future__ import annotations

import re

from maskmydocs.detectors.base import BaseDetector, DetectionBuilder
from maskmydocs.detectors.india.validators import iban_validate, luhn_validate
from maskmydocs.models.document import TextUnit
from maskmydocs.models.entities import Confidence, EntityType

EMAIL_RE = re.compile(r"(?<![\w.+-])([A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,24})(?![\w.-])")
INTL_PHONE_RE = re.compile(
    r"(?<![\w+])(\+\d{1,3}[\s.-]?(?:\(?\d{1,4}\)?[\s.-]?){1,5}\d{2,4})(?![\w])"
)
US_PHONE_RE = re.compile(r"(?<![\d])((?:\(\d{3}\)\s?|\d{3}[-.])\d{3}[-.]\d{4})(?![\d])")
CREDIT_CARD_RE = re.compile(r"(?<![\d])((?:\d[ -]?){13,19})(?![\d])")
IPV4_RE = re.compile(
    r"(?<![\w.])((?:(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)\.){3}"
    r"(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d))(?![\w.])"
)
IPV6_RE = re.compile(
    r"(?<![\w:])((?:[A-Fa-f0-9]{1,4}:){2,7}[A-Fa-f0-9]{1,4})(?![\w:])"
)
URL_RE = re.compile(r"\b(https?://[^\s<>\"')]+)")
SSN_RE = re.compile(r"(?<!\d)(\d{3}-\d{2}-\d{4})(?!\d)")
IBAN_RE = re.compile(r"(?<![A-Z0-9])([A-Z]{2}\d{2}[A-Z0-9]{11,30})(?![A-Z0-9])")
USERNAME_RE = re.compile(r"(?<![\w@/])(@[A-Za-z0-9_]{3,30})(?![\w@])")

_MONTHS = (
    r"Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|"
    r"Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?"
)
DATE_RE = re.compile(
    rf"(?<!\d)((?:\d{{1,2}}[/-]\d{{1,2}}[/-]\d{{2,4}})|(?:\d{{1,2}}\s+(?:{_MONTHS})\.?,?\s+\d{{4}})|(?:(?:{_MONTHS})\s+\d{{1,2}},?\s+\d{{4}}))(?!\d)",
    re.IGNORECASE,
)
DOB_CONTEXT_RE = re.compile(
    r"(?:d\.?o\.?b\.?|date\s+of\s+birth|birth\s*date|born\s+on|born)\s*[:\-]?\s*$",
    re.IGNORECASE,
)


class RegexDetector(BaseDetector):
    """High-precision pattern detectors shared by every document type."""

    name = "general_regex"
    method = "regex"
    entities = {
        EntityType.EMAIL,
        EntityType.PHONE,
        EntityType.CREDIT_CARD,
        EntityType.IP_ADDRESS,
        EntityType.URL,
        EntityType.USERNAME,
        EntityType.SSN,
        EntityType.IBAN,
        EntityType.DATE_OF_BIRTH,
    }

    def analyze(self, unit: TextUnit, *, builder: DetectionBuilder) -> list:
        text = unit.text
        found = []

        for match in EMAIL_RE.finditer(text):
            value = match.group(1)
            found.append(
                builder.make(
                    unit,
                    EntityType.EMAIL,
                    value,
                    match.start(1),
                    match.end(1),
                    rule="email_pattern",
                    confidence=Confidence.HIGH,
                )
            )

        for match in CREDIT_CARD_RE.finditer(text):
            value = match.group(1)
            if not luhn_validate(value):
                continue
            found.append(
                builder.make(
                    unit,
                    EntityType.CREDIT_CARD,
                    value.strip(),
                    match.start(1),
                    match.end(1),
                    rule="card_luhn",
                    confidence=Confidence.HIGH,
                    context="Luhn checksum verified",
                )
            )

        for regex, rule in ((US_PHONE_RE, "us_phone"), (INTL_PHONE_RE, "international_phone")):
            for match in regex.finditer(text):
                value = match.group(1).strip()
                if len(re.sub(r"\D", "", value)) < 8:
                    continue
                found.append(
                    builder.make(
                        unit,
                        EntityType.PHONE,
                        value,
                        match.start(1),
                        match.end(1),
                        rule=rule,
                        confidence=Confidence.MEDIUM,
                    )
                )

        for match in IPV4_RE.finditer(text):
            found.append(
                builder.make(
                    unit,
                    EntityType.IP_ADDRESS,
                    match.group(1),
                    match.start(1),
                    match.end(1),
                    rule="ipv4",
                    confidence=Confidence.HIGH,
                )
            )

        for match in IPV6_RE.finditer(text):
            found.append(
                builder.make(
                    unit,
                    EntityType.IP_ADDRESS,
                    match.group(1),
                    match.start(1),
                    match.end(1),
                    rule="ipv6",
                    confidence=Confidence.MEDIUM,
                )
            )

        for match in URL_RE.finditer(text):
            found.append(
                builder.make(
                    unit,
                    EntityType.URL,
                    match.group(1),
                    match.start(1),
                    match.end(1),
                    rule="url",
                    confidence=Confidence.HIGH,
                )
            )

        for match in SSN_RE.finditer(text):
            found.append(
                builder.make(
                    unit,
                    EntityType.SSN,
                    match.group(1),
                    match.start(1),
                    match.end(1),
                    rule="us_ssn",
                    confidence=Confidence.HIGH,
                )
            )

        for match in IBAN_RE.finditer(text):
            value = match.group(1)
            if not iban_validate(value):
                continue
            found.append(
                builder.make(
                    unit,
                    EntityType.IBAN,
                    value,
                    match.start(1),
                    match.end(1),
                    rule="iban_mod97",
                    confidence=Confidence.HIGH,
                )
            )

        for match in USERNAME_RE.finditer(text):
            found.append(
                builder.make(
                    unit,
                    EntityType.USERNAME,
                    match.group(1),
                    match.start(1),
                    match.end(1),
                    rule="handle_prefix",
                    confidence=Confidence.LOW,
                    review_required=True,
                )
            )

        for match in DATE_RE.finditer(text):
            prefix = text[max(0, match.start(1) - 32) : match.start(1)]
            if not DOB_CONTEXT_RE.search(prefix):
                continue
            found.append(
                builder.make(
                    unit,
                    EntityType.DATE_OF_BIRTH,
                    match.group(1),
                    match.start(1),
                    match.end(1),
                    rule="dob_context",
                    confidence=Confidence.MEDIUM,
                    review_required=True,
                )
            )

        return found
