"""Custom rules, policy resolution and rule-file errors."""

from __future__ import annotations

from pathlib import Path

import pytest

from maskmydocs.detectors.custom import CustomDetector, load_rules
from maskmydocs.errors import DetectionError, PolicyError
from maskmydocs.models.document import TextUnit
from maskmydocs.models.entities import EntityType
from maskmydocs.models.policy import PolicyAction
from maskmydocs.privacy.policies import get_policy, load_policy_file

RULE_YAML = """
rules:
  - name: employee_id
    entity: EMPLOYEE_ID
    pattern: '\\bEMP-\\d{6}\\b'
    confidence: high
    label: Employee ID
  - name: luhn_badge
    entity: BADGE
    pattern: '\\b(?:\\d[ -]?){13,19}\\b'
    validator: luhn
"""


def test_custom_rules_detect_and_validate(tmp_path: Path):
    rule_file = tmp_path / "rules.yaml"
    rule_file.write_text(RULE_YAML, encoding="utf-8")
    rules = load_rules(rule_file)
    detector = CustomDetector(rules)
    unit = TextUnit(index=0, page=1, text="EMP-004281 used card 4111111111111111")
    detections = detector.analyze_all([unit])
    labels = {item.label for item in detections}
    assert "Employee ID" in labels
    assert all(item.entity_type == EntityType.CUSTOM for item in detections)
    # invalid luhn must be rejected by the validator
    unit2 = TextUnit(index=0, page=1, text="EMP-004281 card 4111111111111112")
    assert not [d for d in detector.analyze_all([unit2]) if d.label == "BADGE"]


def test_invalid_rule_file(tmp_path: Path):
    bad = tmp_path / "bad.yaml"
    bad.write_text("rules:\n  - name: broken\n    pattern: '('\n", encoding="utf-8")
    with pytest.raises(DetectionError):
        load_rules(bad)
    with pytest.raises(DetectionError):
        load_rules(tmp_path / "missing.yaml")


def test_policy_actions():
    policy = get_policy("resume_sharing")
    assert policy.action_for(EntityType.EMAIL) == PolicyAction.REDACT
    assert policy.action_for(EntityType.PERSON) == PolicyAction.PRESERVE
    assert policy.action_for(EntityType.DATE_OF_BIRTH) == PolicyAction.REVIEW
    assert policy.default_action == PolicyAction.PRESERVE


def test_minimal_policy_reviews_contact_details():
    policy = get_policy("minimal")
    assert policy.action_for(EntityType.AADHAAR) == PolicyAction.REDACT
    assert policy.action_for(EntityType.EMAIL) == PolicyAction.REVIEW
    assert policy.action_for(EntityType.PERSON) == PolicyAction.PRESERVE


def test_unknown_policy():
    with pytest.raises(PolicyError):
        get_policy("does_not_exist")


def test_load_policy_file_example():
    path = Path(__file__).resolve().parents[2] / "src/maskmydocs/data/policies.example.yaml"
    policy = load_policy_file(path)
    assert policy.name == "research_dataset_sharing"
    assert policy.action_for(EntityType.PERSON) == PolicyAction.PSEUDONYMIZE
    assert policy.action_for(EntityType.ORGANIZATION) == PolicyAction.PRESERVE
    assert EntityType.OTP in policy.reviewed()


def test_builtin_example_rules_load():
    path = Path(__file__).resolve().parents[2] / "src/maskmydocs/data/custom_rules.example.yaml"
    rules = load_rules(path)
    assert {rule.name for rule in rules} >= {"employee_id", "customer_number"}
