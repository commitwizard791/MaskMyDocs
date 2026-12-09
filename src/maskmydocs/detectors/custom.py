"""User/developer-defined detection rules loaded from YAML or JSON."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field, field_validator

from maskmydocs.detectors.base import BaseDetector, DetectionBuilder
from maskmydocs.detectors.india import validators as india
from maskmydocs.errors import DetectionError
from maskmydocs.models.document import TextUnit
from maskmydocs.models.entities import Confidence, EntityType

_SUPPORTED_VALIDATORS = {
    "none",
    "luhn",
    "verhoeff",
    "aadhaar",
    "pan",
    "ifsc",
    "gstin",
    "upi",
    "pincode",
    "mobile",
    "credit_card",
}


class CustomRule(BaseModel):
    """A single custom recognizer definition."""

    name: str
    pattern: str
    entity: str = "CUSTOM"
    description: str = ""
    validator: str = "none"
    flags: str = ""
    confidence: Confidence = Confidence.MEDIUM
    review_required: bool = False
    label: str | None = None

    @field_validator("name", "pattern")
    @classmethod
    def _required(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("must not be empty")
        return value

    @field_validator("validator")
    @classmethod
    def _validator_known(cls, value: str) -> str:
        base = value.split(":", 1)[0]
        if base not in _SUPPORTED_VALIDATORS and base != "regex":
            raise ValueError(
                f"unknown validator {value!r}; supported: "
                f"{', '.join(sorted(_SUPPORTED_VALIDATORS))}, regex:<pattern>"
            )
        return value

    def compiled(self) -> re.Pattern[str]:
        flags = 0
        if "i" in self.flags:
            flags |= re.IGNORECASE
        if "m" in self.flags:
            flags |= re.MULTILINE
        if "s" in self.flags:
            flags |= re.DOTALL
        try:
            return re.compile(self.pattern, flags)
        except re.error as exc:
            raise DetectionError(f"Rule {self.name!r} has an invalid pattern: {exc}") from exc

    def entity_type(self) -> EntityType:
        try:
            return EntityType(self.entity.upper())
        except ValueError:
            return EntityType.CUSTOM

    def run_validator(self, value: str) -> bool:
        kind, _, argument = self.validator.partition(":")
        if kind == "none":
            return True
        if kind == "regex":
            return bool(re.fullmatch(argument, value))
        handlers = {
            "luhn": india.luhn_validate,
            "verhoeff": india.verhoeff_validate,
            "aadhaar": india.validate_aadhaar,
            "pan": india.validate_pan,
            "ifsc": india.validate_ifsc,
            "gstin": india.validate_gstin,
            "upi": india.validate_upi_id,
            "pincode": india.validate_pincode,
            "mobile": india.validate_indian_mobile,
            "credit_card": india.luhn_validate,
        }
        handler = handlers.get(kind)
        return handler(value) if handler else True


class CustomDetector(BaseDetector):
    """Detector that runs a set of custom rules."""

    name = "custom_rules"
    method = "custom_rule"

    def __init__(self, rules: list[CustomRule]) -> None:
        self.rules = rules
        self.entities = {rule.entity_type() for rule in rules}

    def analyze(self, unit: TextUnit, *, builder: DetectionBuilder) -> list:
        found = []
        for rule in self.rules:
            regex = rule.compiled()
            for match in regex.finditer(unit.text):
                value = match.group(0)
                if not value.strip():
                    continue
                if not rule.run_validator(value):
                    continue
                entity = rule.entity_type()
                label = rule.label or (rule.entity if entity == EntityType.CUSTOM else None)
                found.append(
                    builder.make(
                        unit,
                        entity,
                        value,
                        match.start(0),
                        match.end(0),
                        rule=rule.name,
                        confidence=rule.confidence,
                        review_required=rule.review_required,
                        method="custom_rule",
                        context=rule.description or None,
                        label=label,
                    )
                )
        return found


def load_rules(path: str | Path) -> list[CustomRule]:
    """Load rules from a YAML or JSON file.

    Accepted shapes::

        rules:
          - name: employee_id
            entity: EMPLOYEE_ID
            pattern: 'EMP-\\d{6}'
            validator: none

    or a bare list of rule objects.
    """
    rule_path = Path(path)
    if not rule_path.exists():
        raise DetectionError(f"Custom rule file not found: {rule_path}")
    raw = rule_path.read_text(encoding="utf-8")
    try:
        if rule_path.suffix.lower() in {".yaml", ".yml"}:
            data: Any = yaml.safe_load(raw) or {}
        else:
            data = json.loads(raw or "{}")
    except Exception as exc:
        raise DetectionError(f"Could not parse rule file {rule_path}: {exc}") from exc

    if isinstance(data, dict):
        entries = data.get("rules", [])
    elif isinstance(data, list):
        entries = data
    else:
        raise DetectionError(f"Rule file {rule_path} must contain a list or a 'rules' key")

    rules: list[CustomRule] = []
    for entry in entries:
        try:
            rules.append(CustomRule.model_validate(entry))
        except Exception as exc:
            raise DetectionError(f"Invalid rule in {rule_path}: {exc}") from exc
    for rule in rules:
        rule.compiled()  # fail fast on bad patterns
    return rules


def load_rule_dirs(paths: list[str | Path]) -> list[CustomRule]:
    rules: list[CustomRule] = []
    for path in paths:
        candidate = Path(path)
        if candidate.is_dir():
            for file in sorted(candidate.iterdir()):
                if file.suffix.lower() in {".yaml", ".yml", ".json"}:
                    rules.extend(load_rules(file))
        elif candidate.is_file():
            rules.extend(load_rules(candidate))
        else:
            raise DetectionError(f"Rule path not found: {candidate}")
    return rules


class RuleFileInfo(BaseModel):
    """Summary of a loaded rule file, used by the CLI/API."""

    path: str
    rules: int
    names: list[str] = Field(default_factory=list)
