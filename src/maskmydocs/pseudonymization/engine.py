"""Consistent format-aware pseudonymization."""

from __future__ import annotations

import re
from typing import Any

from maskmydocs.models.entities import EntityType

_PREFIX: dict[EntityType, str] = {
    EntityType.PERSON: "PERSON",
    EntityType.EMAIL: "EMAIL",
    EntityType.PHONE: "PHONE",
    EntityType.IN_MOBILE: "PHONE",
    EntityType.ADDRESS: "ADDRESS",
    EntityType.ORGANIZATION: "ORG",
    EntityType.AADHAAR: "AADHAAR",
    EntityType.PAN: "PAN",
    EntityType.IN_PASSPORT: "PASSPORT",
    EntityType.PASSPORT: "PASSPORT",
    EntityType.VOTER_ID: "VOTER",
    EntityType.DRIVING_LICENCE: "DL",
    EntityType.VEHICLE_REG: "VEHICLE",
    EntityType.CREDIT_CARD: "CARD",
    EntityType.BANK_ACCOUNT: "ACCOUNT",
    EntityType.IN_BANK_ACCOUNT: "ACCOUNT",
    EntityType.IFSC: "IFSC",
    EntityType.UPI_ID: "UPI",
    EntityType.GSTIN: "GSTIN",
    EntityType.IP_ADDRESS: "IP",
    EntityType.USERNAME: "USER",
    EntityType.DATE_OF_BIRTH: "DOB",
    EntityType.URL: "URL",
    EntityType.OTP: "OTP",
}


def _normalize(value: str, entity: EntityType) -> str:
    if entity in {
        EntityType.EMAIL,
        EntityType.USERNAME,
        EntityType.URL,
        EntityType.UPI_ID,
    }:
        return value.strip().casefold()
    return re.sub(r"[^0-9A-Za-z]", "", value).casefold()


class Pseudonymizer:
    """Assigns stable synthetic identifiers to repeated values.

    The mapping itself is sensitive. It stays in memory unless the caller
    explicitly exports it through the encrypted vault.
    """

    def __init__(self, existing: dict[tuple[str, str], str] | None = None) -> None:
        self._mapping: dict[tuple[str, str], str] = dict(existing or {})
        self._counters: dict[str, int] = {}

    def assign(self, entity_type: EntityType, value: str) -> str:
        key = (entity_type.value, _normalize(value, entity_type))
        if key in self._mapping:
            return self._mapping[key]
        prefix = _PREFIX.get(entity_type, entity_type.value)
        self._counters[prefix] = self._counters.get(prefix, 0) + 1
        label = f"{prefix}_{self._counters[prefix]:03d}"
        self._mapping[key] = label
        return label

    def label_for(self, entity_type: EntityType, value: str) -> str | None:
        return self._mapping.get((entity_type.value, _normalize(value, entity_type)))

    def seed_counter(self, prefix: str, value: int) -> None:
        self._counters[prefix] = max(self._counters.get(prefix, 0), value)

    @property
    def mapping(self) -> dict[tuple[str, str], str]:
        return dict(self._mapping)

    def export(self) -> dict[str, Any]:
        return {
            "counters": dict(self._counters),
            "mapping": [
                {"entity": entity, "value": value, "label": label}
                for (entity, value), label in self._mapping.items()
            ],
        }

    @classmethod
    def from_export(cls, data: dict[str, Any]) -> Pseudonymizer:
        engine = cls()
        for entry in data.get("mapping", []):
            key = (entry["entity"], entry["value"])
            engine._mapping[key] = entry["label"]
        for prefix, value in data.get("counters", {}).items():
            engine._counters[prefix] = int(value)
        return engine

    def clear(self) -> None:
        self._mapping.clear()
        self._counters.clear()


def format_preserving_mask(value: str) -> str:
    """Mask a value while keeping separators and the last three characters."""
    if "@" in value and value.count("@") == 1:
        local, domain = value.split("@", 1)
        masked_local = (local[:1] + "*" * (len(local) - 1)) if len(local) > 1 else "*"
        if "." in domain:
            name, tld = domain.rsplit(".", 1)
            return f"{masked_local}@{'*' * max(1, len(name))}.{tld}"
        return f"{masked_local}@{'*' * max(1, len(domain))}"

    chars = list(value)
    alphanumeric = [index for index, char in enumerate(chars) if char.isalnum()]
    keep = 3 if len(alphanumeric) > 3 else 0
    for index in alphanumeric[: len(alphanumeric) - keep]:
        chars[index] = "X"
    return "".join(chars)
