"""Validators for Indian identity and financial identifiers.

Everything here validates *format and checksum*. A passing validator means the
value is well-formed — it does not prove the identifier is genuine, active or
belongs to anyone. MaskMyDocs reports these as candidates, never as facts.
"""

from __future__ import annotations

import re

_VERHOEFF_D = [
    [0, 1, 2, 3, 4, 5, 6, 7, 8, 9],
    [1, 2, 3, 4, 0, 6, 7, 8, 9, 5],
    [2, 3, 4, 0, 1, 7, 8, 9, 5, 6],
    [3, 4, 0, 1, 2, 8, 9, 5, 6, 7],
    [4, 0, 1, 2, 3, 9, 5, 6, 7, 8],
    [5, 9, 8, 7, 6, 0, 4, 3, 2, 1],
    [6, 5, 9, 8, 7, 1, 0, 4, 3, 2],
    [7, 6, 5, 9, 8, 2, 1, 0, 4, 3],
    [8, 7, 6, 5, 9, 3, 2, 1, 0, 4],
    [9, 8, 7, 6, 5, 4, 3, 2, 1, 0],
]
_VERHOEFF_P = [
    [0, 1, 2, 3, 4, 5, 6, 7, 8, 9],
    [1, 5, 7, 6, 2, 8, 3, 0, 9, 4],
    [5, 8, 0, 3, 7, 9, 6, 1, 4, 2],
    [8, 9, 1, 6, 0, 4, 3, 5, 2, 7],
    [9, 4, 5, 3, 1, 2, 6, 8, 7, 0],
    [4, 2, 8, 6, 5, 7, 3, 9, 0, 1],
    [2, 7, 9, 3, 8, 0, 6, 4, 1, 5],
    [7, 0, 4, 6, 9, 1, 3, 2, 5, 8],
]
_VERHOEFF_INV = [0, 4, 3, 2, 1, 5, 6, 7, 8, 9]

_AADHAAR_RE = re.compile(r"^[2-9]\d{3}[ -]?\d{4}[ -]?\d{4}$")
_PAN_RE = re.compile(r"^[A-Z]{3}[ABCFGHLJPTK][A-Z]\d{4}[A-Z]$")
_IFSC_RE = re.compile(r"^[A-Z]{4}0[A-Z0-9]{6}$")
_GSTIN_RE = re.compile(r"^\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]$")
_VOTER_RE = re.compile(r"^[A-Z]{3}\d{7}$")
_PASSPORT_RE = re.compile(r"^[A-Z]\d{7}$")
_DRIVING_LICENCE_RE = re.compile(r"^[A-Z]{2}[- ]?\d{2}[- ]?\d{4}[- ]?\d{7}$")
_DRIVING_LICENCE_OLD_RE = re.compile(r"^[A-Z]{2}[- ]?\d{13}$")
_VEHICLE_RE = re.compile(r"^[A-Z]{2}[- ]?\d{1,2}[- ]?[A-Z]{1,3}[- ]?\d{4}$")
_MOBILE_RE = re.compile(r"^(?:\+?91|0)?[6-9]\d{9}$")
_UPI_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{1,255}@[A-Za-z][A-Za-z0-9]{1,30}$")

GSTIN_STATE_CODES = {
    "01", "02", "03", "04", "05", "06", "07", "08", "09", "10", "11", "12", "13",
    "14", "15", "16", "17", "18", "19", "20", "21", "22", "23", "24", "26", "27",
    "28", "29", "30", "31", "32", "33", "34", "35", "36", "37", "38", "96", "97",
    "99",
}
_GSTIN_ALPHABET = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"


def digits_only(value: str) -> str:
    return re.sub(r"\D", "", value)


def verhoeff_checksum(number: str) -> int:
    """Return the Verhoeff check digit for ``number`` (digits only)."""
    digits = digits_only(number)
    c = 0
    for index, char in enumerate(reversed(digits)):
        c = _VERHOEFF_D[c][_VERHOEFF_P[(index + 1) % 8][int(char)]]
    return _VERHOEFF_INV[c]


def verhoeff_validate(number: str) -> bool:
    digits = digits_only(number)
    if not digits.isdigit() or not digits:
        return False
    c = 0
    for index, char in enumerate(reversed(digits)):
        c = _VERHOEFF_D[c][_VERHOEFF_P[index % 8][int(char)]]
    return c == 0


def gstin_checksum(prefix: str) -> str:
    total = 0
    for index, char in enumerate(prefix):
        value = _GSTIN_ALPHABET.index(char)
        factor = 2 if index % 2 else 1
        product = value * factor
        total += product // 36 + product % 36
    return _GSTIN_ALPHABET[(36 - total % 36) % 36]


def validate_aadhaar(value: str) -> bool:
    """Aadhaar candidate: 12 digits, plausible first digit and Verhoeff digit."""
    if not _AADHAAR_RE.match(value.strip().upper()):
        return False
    number = digits_only(value)
    if len(number) != 12 or number[0] in "01":
        return False
    if len(set(number)) == 1:
        return False
    return verhoeff_validate(number)


def aadhaar_format_valid(value: str) -> bool:
    return bool(_AADHAAR_RE.match(value.strip().upper()))


def validate_pan(value: str) -> bool:
    return bool(_PAN_RE.match(value.strip().upper()))


def validate_ifsc(value: str) -> bool:
    return bool(_IFSC_RE.match(value.strip().upper()))


def validate_gstin(value: str) -> bool:
    candidate = value.strip().upper()
    if not _GSTIN_RE.match(candidate):
        return False
    if candidate[:2] not in GSTIN_STATE_CODES:
        return False
    return gstin_checksum(candidate[:14]) == candidate[14]


def validate_voter_id(value: str) -> bool:
    return bool(_VOTER_RE.match(value.strip().upper()))


def validate_indian_passport(value: str) -> bool:
    return bool(_PASSPORT_RE.match(value.strip().upper()))


def validate_driving_licence(value: str) -> bool:
    candidate = value.strip().upper()
    return bool(_DRIVING_LICENCE_RE.match(candidate) or _DRIVING_LICENCE_OLD_RE.match(candidate))


def validate_vehicle_registration(value: str) -> bool:
    return bool(_VEHICLE_RE.match(value.strip().upper()))


def validate_indian_mobile(value: str) -> bool:
    candidate = re.sub(r"[\s()-]", "", value.strip())
    return bool(_MOBILE_RE.match(candidate))


def validate_upi_id(value: str) -> bool:
    candidate = value.strip()
    if not _UPI_RE.match(candidate):
        return False
    domain = candidate.rsplit("@", 1)[-1]
    # UPI handles use dot-free bank handles (@okhdfcbank, @ybl, @paytm, @upi...).
    # Anything with a TLD-like domain is an email address, not a UPI id.
    return "." not in domain


def validate_pincode(value: str) -> bool:
    candidate = value.strip()
    return bool(re.match(r"^[1-9]\d{5}$", candidate))


def bank_account_candidate(value: str) -> bool:
    number = digits_only(value)
    if not 9 <= len(number) <= 18:
        return False
    return len(set(number)) > 1


def luhn_validate(number: str) -> bool:
    digits = digits_only(number)
    if not 12 <= len(digits) <= 19:
        return False
    total = 0
    reverse = digits[::-1]
    for index, char in enumerate(reverse):
        value = int(char)
        if index % 2 == 1:
            value *= 2
            if value > 9:
                value -= 9
        total += value
    return total % 10 == 0


def iban_validate(value: str) -> bool:
    candidate = re.sub(r"\s+", "", value).upper()
    if not 15 <= len(candidate) <= 34 or not candidate[:2].isalpha():
        return False
    rearranged = candidate[4:] + candidate[:4]
    digits = "".join(str(int(char, 36)) for char in rearranged if char.isalnum())
    try:
        return int(digits) % 97 == 1
    except ValueError:
        return False


def pan_entity_kind(value: str) -> str | None:
    """Return a human label for the PAN holder category, if recognizable."""
    mapping = {
        "A": "Association of Persons",
        "B": "Body of Individuals",
        "C": "Company",
        "F": "Firm",
        "G": "Government",
        "H": "Hindu Undivided Family",
        "L": "Local Authority",
        "J": "Artificial Juridical Person",
        "P": "Individual",
        "T": "Trust",
        "K": "Partnership",
    }
    candidate = value.strip().upper()
    if len(candidate) == 10 and candidate[3] in mapping:
        return mapping[candidate[3]]
    return None
