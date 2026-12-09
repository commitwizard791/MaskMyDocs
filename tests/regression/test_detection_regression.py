"""Detection and redaction regression guard.

Each case protects a recognizer that previously shipped working. A new rule or
refactor that silently stops finding one of these identifiers fails the build,
which is the whole point of the "Redaction Regression Tests" feature.
"""

from __future__ import annotations

import pytest

from maskmydocs import MaskMyDocs
from maskmydocs.detectors.contextual import adjust, dedupe
from maskmydocs.detectors.heuristics import HeuristicDetector
from maskmydocs.detectors.india import IndiaDetector
from maskmydocs.detectors.regex import RegexDetector
from maskmydocs.models.document import TextUnit
from maskmydocs.models.entities import EntityType


def detect(text: str):
    unit = TextUnit(index=0, page=1, text=text)
    detections = []
    for detector in (RegexDetector(), IndiaDetector(), HeuristicDetector()):
        detections.extend(detector.analyze_all([unit]))
    adjust(detections, unit)
    return dedupe(detections)


def test_expected_entities_still_detected(identifiers):
    cases = [
        ("Email: rahul@example.com", EntityType.EMAIL),
        ("Mobile: +91 98765 43210", EntityType.IN_MOBILE),
        (f"Aadhaar: {identifiers['aadhaar_pretty']}", EntityType.AADHAAR),
        ("PAN: ABCPD1234E", EntityType.PAN),
        (f"GSTIN: {identifiers['gstin']}", EntityType.GSTIN),
        ("IFSC: HDFC0001234", EntityType.IFSC),
        ("UPI: rahul@okhdfcbank", EntityType.UPI_ID),
        ("Account No: 123456789012", EntityType.IN_BANK_ACCOUNT),
        (f"Card: {identifiers['card']}", EntityType.CREDIT_CARD),
        ("Server 192.168.1.20", EntityType.IP_ADDRESS),
        ("Passport: M1234567", EntityType.IN_PASSPORT),
        ("Voter ID: ABC1234567", EntityType.VOTER_ID),
        ("PIN code: 411001", EntityType.IN_PINCODE),
        ("DOB: 12/05/1994", EntityType.DATE_OF_BIRTH),
        ("Address: 42 MG Road, Pune", EntityType.ADDRESS),
        ("Name: Rahul Sharma", EntityType.PERSON),
        ("Card on file 4111 1111 1111 1111", EntityType.CREDIT_CARD),
    ]
    for text, expected in cases:
        found = {item.entity_type for item in detect(text)}
        assert expected in found, f"{expected} not detected in {text!r} (found {found})"


@pytest.mark.parametrize(
    "text",
    [
        "Invoice No: 2026-0042",
        "Order 123456789012 shipped",
        "Meeting on 12/05/2024",
        "Version 1.2.3.4",
    ],
)
def test_no_spurious_identity_detection(text):
    found = {item.entity_type for item in detect(text)}
    assert EntityType.AADHAAR not in found
    assert EntityType.PAN not in found
    assert EntityType.CREDIT_CARD not in found
    assert EntityType.IN_BANK_ACCOUNT not in found


@pytest.mark.parametrize(
    "style", ["black_box", "remove", "partial_mask", "label", "pseudonym"]
)
def test_redaction_never_leaves_values(style, sample_text, tmp_path, pii):
    output = tmp_path / f"out_{style}.txt"
    MaskMyDocs().redact(sample_text, output, style=style)
    text = output.read_text(encoding="utf-8")
    assert pii["email"] not in text
    assert pii["pan"] not in text
    if style != "partial_mask":
        assert pii["card"] not in text
        assert pii["aadhaar"] not in text.replace(" ", "")
