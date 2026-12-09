"""Detector behaviour on isolated text units."""

from __future__ import annotations

from maskmydocs.detectors.contextual import adjust, dedupe
from maskmydocs.detectors.heuristics import HeuristicDetector
from maskmydocs.detectors.india import IndiaDetector
from maskmydocs.detectors.regex import RegexDetector
from maskmydocs.models.document import TextUnit
from maskmydocs.models.entities import Confidence, EntityType


def detect(text: str):
    unit = TextUnit(index=0, page=1, text=text)
    detections = []
    for detector in (RegexDetector(), IndiaDetector(), HeuristicDetector()):
        detections.extend(detector.analyze_all([unit]))
    adjust(detections, unit)
    return dedupe(detections)


def by_type(detections):
    return {detection.entity_type: detection for detection in detections}


def test_email_and_phone():
    found = by_type(detect("Write to rahul.s@example.com or call +1 415 555 0100."))
    assert found[EntityType.EMAIL].confidence == Confidence.HIGH
    assert found[EntityType.PHONE].value == "+1 415 555 0100"


def test_india_identifiers_are_checksum_candidates(identifiers):
    found = by_type(
        detect(
            f"Aadhaar: {identifiers['aadhaar_pretty']}; PAN: ABCPD1234E; "
            f"GSTIN {identifiers['gstin']}; IFSC HDFC0001234; UPI rahul@okhdfcbank"
        )
    )
    assert found[EntityType.AADHAAR].confidence == Confidence.HIGH
    assert "checksum verified" in (found[EntityType.AADHAAR].context or "")
    assert found[EntityType.PAN].value == "ABCPD1234E"
    assert found[EntityType.GSTIN].confidence == Confidence.HIGH
    assert found[EntityType.IFSC].value == "HDFC0001234"
    assert found[EntityType.UPI_ID].value == "rahul@okhdfcbank"


def test_invalid_aadhaar_is_downgraded():
    found = by_type(detect("Aadhaar: 2345 6789 0123"))
    assert found[EntityType.AADHAAR].confidence == Confidence.MEDIUM
    assert found[EntityType.AADHAAR].review_required


def test_mobile_wins_over_generic_phone():
    found = detect("Mobile: +91 98765 43210")
    types = {item.entity_type for item in found}
    assert EntityType.IN_MOBILE in types
    assert EntityType.PHONE not in types


def test_otp_requires_context():
    assert EntityType.OTP not in by_type(detect("Invoice number 482913"))
    from maskmydocs.detectors.contextual import ContextualDetector

    unit = TextUnit(index=0, page=1, text="Your OTP is 482913 do not share it")
    detections = ContextualDetector().analyze_all([unit])
    assert any(item.entity_type == EntityType.OTP for item in detections)


def test_bank_account_requires_context():
    assert EntityType.IN_BANK_ACCOUNT not in by_type(detect("Order 123456789012 shipped"))
    assert EntityType.IN_BANK_ACCOUNT in by_type(detect("Account No: 123456789012"))


def test_card_requires_luhn(identifiers):
    found = by_type(detect(f"Card {identifiers['card']}"))
    assert found[EntityType.CREDIT_CARD].confidence == Confidence.HIGH
    assert EntityType.CREDIT_CARD not in by_type(detect("Card 4539578763621487"))


def test_dob_requires_context():
    assert EntityType.DATE_OF_BIRTH not in by_type(detect("Meeting on 12/05/2024"))
    assert EntityType.DATE_OF_BIRTH in by_type(detect("DOB: 12/05/1994"))


def test_name_and_address_heuristics():
    found = by_type(detect("Name: Rahul Sharma\nAddress: 42 MG Road, Pune 411001"))
    assert found[EntityType.PERSON].value == "Rahul Sharma"
    assert found[EntityType.PERSON].review_required
    assert found[EntityType.ADDRESS].review_required


def test_sample_values_are_demoted():
    found = by_type(detect("Example: rahul@example.com"))
    assert found[EntityType.EMAIL].confidence == Confidence.MEDIUM


def test_ip_and_url():
    found = by_type(detect("Server 10.0.0.4 and https://internal.example.com/report"))
    assert found[EntityType.IP_ADDRESS].value == "10.0.0.4"
    assert found[EntityType.URL].value == "https://internal.example.com/report"
