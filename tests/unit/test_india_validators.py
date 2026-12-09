"""Checksum and format validation for the Indian PII pack."""

from __future__ import annotations

import pytest

from maskmydocs.detectors.india.validators import (
    bank_account_candidate,
    gstin_checksum,
    iban_validate,
    luhn_validate,
    pan_entity_kind,
    validate_aadhaar,
    validate_driving_licence,
    validate_gstin,
    validate_ifsc,
    validate_indian_mobile,
    validate_indian_passport,
    validate_pan,
    validate_pincode,
    validate_upi_id,
    validate_vehicle_registration,
    validate_voter_id,
    verhoeff_checksum,
    verhoeff_validate,
)


def test_verhoeff_roundtrip(identifiers):
    aadhaar = identifiers["aadhaar"]
    assert verhoeff_validate(aadhaar)
    tampered = aadhaar[:-1] + ("0" if aadhaar[-1] != "0" else "1")
    assert not verhoeff_validate(tampered)
    assert str(verhoeff_checksum(aadhaar[:-1])) == aadhaar[-1]


def test_aadhaar_requires_checksum_and_leading_digit(identifiers):
    assert validate_aadhaar(identifiers["aadhaar"])
    assert validate_aadhaar(identifiers["aadhaar_pretty"])
    assert not validate_aadhaar("1234 5678 9012")  # leading digit + no checksum
    assert not validate_aadhaar("111111111111")
    assert not validate_aadhaar("234567890123")  # wrong checksum


@pytest.mark.parametrize(
    "value",
    ["ABCPD1234E", "AAAPL1234C", "XYZPK9876Z"],
)
def test_pan_format(value):
    assert validate_pan(value)
    assert pan_entity_kind(value)


@pytest.mark.parametrize("value", ["ABCDE1234E", "ABCPD1234", "ABCPD12345", "abcdp1234e"])
def test_pan_rejects_bad_shapes(value):
    assert not validate_pan(value)


def test_gstin_checksum(identifiers):
    assert validate_gstin(identifiers["gstin"])
    tampered = identifiers["gstin"][:-1] + ("A" if identifiers["gstin"][-1] != "A" else "B")
    assert not validate_gstin(tampered)
    assert gstin_checksum("27AAPFU0939F1Z") == identifiers["gstin"][-1]


def test_ifsc_and_account():
    assert validate_ifsc("HDFC0001234")
    assert not validate_ifsc("HDFC1001234")
    assert bank_account_candidate("123456789012")
    assert not bank_account_candidate("1111111111")


def test_mobile_and_upi():
    assert validate_indian_mobile("+91 98765 43210")
    assert validate_indian_mobile("9876543210")
    assert not validate_indian_mobile("1234567890")
    assert validate_upi_id("rahul@okhdfcbank")
    assert not validate_upi_id("rahul@example.com")
    assert not validate_upi_id("not-a-upi")


def test_other_indian_identifiers():
    assert validate_voter_id("ABC1234567")
    assert validate_indian_passport("M1234567")
    assert validate_driving_licence("MH12 20190012345".replace(" ", ""))
    assert validate_vehicle_registration("MH12AB1234")
    assert validate_pincode("411001")
    assert not validate_pincode("011001")


def test_card_luhn_and_iban(identifiers):
    assert luhn_validate(identifiers["card"])
    assert luhn_validate("4111 1111 1111 1111")
    assert not luhn_validate("4111 1111 1111 1112")
    assert iban_validate("GB82 WEST 1234 5698 7654 32")
    assert not iban_validate("GB82 WEST 1234 5698 7654 33")
