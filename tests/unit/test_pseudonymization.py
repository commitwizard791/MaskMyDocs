"""Pseudonym consistency, masking and the encrypted vault."""

from __future__ import annotations

import pytest

from maskmydocs.errors import VaultError
from maskmydocs.models.entities import EntityType
from maskmydocs.pseudonymization import Pseudonymizer, PseudonymVault, format_preserving_mask


def test_consistent_labels():
    engine = Pseudonymizer()
    first = engine.assign(EntityType.PERSON, "Rahul Sharma")
    second = engine.assign(EntityType.PERSON, "rahul  sharma")
    assert first == second == "PERSON_001"
    assert engine.assign(EntityType.PERSON, "Anjali Patil") == "PERSON_002"
    assert engine.assign(EntityType.EMAIL, "a@example.com") == "EMAIL_001"


def test_mapping_export_roundtrip():
    engine = Pseudonymizer()
    engine.assign(EntityType.PAN, "ABCPD1234E")
    exported = engine.export()
    restored = Pseudonymizer.from_export(exported)
    assert restored.assign(EntityType.PAN, "ABCPD1234E") == "PAN_001"


def test_format_preserving_mask():
    assert format_preserving_mask("9876543210") == "XXXXXXX210"
    assert format_preserving_mask("ABCPD1234E") == "XXXXXXX34E"
    masked_email = format_preserving_mask("rahul@example.com")
    assert masked_email.startswith("r****")
    assert masked_email.endswith(".com")
    assert "rahul" not in masked_email


def test_vault_roundtrip(tmp_path):
    engine = Pseudonymizer()
    engine.assign(EntityType.PERSON, "Rahul Sharma")
    path = tmp_path / "vault.json"
    PseudonymVault.save(engine, path, "correct horse battery staple")
    text = path.read_text(encoding="utf-8")
    assert "Rahul" not in text  # encrypted at rest
    restored = PseudonymVault.load(path, "correct horse battery staple")
    assert restored.label_for(EntityType.PERSON, "Rahul Sharma") == "PERSON_001"


def test_vault_wrong_passphrase(tmp_path):
    engine = Pseudonymizer()
    engine.assign(EntityType.EMAIL, "a@example.com")
    path = tmp_path / "vault.json"
    PseudonymVault.save(engine, path, "right")
    with pytest.raises(VaultError):
        PseudonymVault.load(path, "wrong")
