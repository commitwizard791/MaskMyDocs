"""Privacy policy models and action resolution."""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, Field, field_validator

from maskmydocs.errors import PolicyError
from maskmydocs.models.entities import EntityType, RedactionStyle


class PolicyAction(str, Enum):
    REDACT = "redact"
    PRESERVE = "preserve"
    REVIEW = "review"
    PSEUDONYMIZE = "pseudonymize"
    MASK = "mask"


class PolicyRule(BaseModel):
    entity_type: EntityType
    action: PolicyAction = PolicyAction.REDACT
    style: RedactionStyle | None = None
    note: str | None = None


class Policy(BaseModel):
    """A reusable, document-aware redaction policy."""

    name: str
    description: str = ""
    applies_to: list[str] = Field(default_factory=list)
    default_action: PolicyAction = PolicyAction.REDACT
    rules: list[PolicyRule] = Field(default_factory=list)
    review_entities: list[EntityType] = Field(default_factory=list)

    @field_validator("name")
    @classmethod
    def _name_not_empty(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("policy name must not be empty")
        return value

    def action_for(self, entity_type: EntityType) -> PolicyAction:
        for rule in self.rules:
            if rule.entity_type == entity_type:
                return rule.action
        return self.default_action

    def style_for(self, entity_type: EntityType) -> RedactionStyle | None:
        for rule in self.rules:
            if rule.entity_type == entity_type:
                return rule.style
        return None

    def redactable(self) -> list[EntityType]:
        return [
            rule.entity_type
            for rule in self.rules
            if rule.action in {PolicyAction.REDACT, PolicyAction.PSEUDONYMIZE, PolicyAction.MASK}
        ]

    def preserved(self) -> list[EntityType]:
        return [rule.entity_type for rule in self.rules if rule.action == PolicyAction.PRESERVE]

    def reviewed(self) -> list[EntityType]:
        explicit = {rule.entity_type for rule in self.rules if rule.action == PolicyAction.REVIEW}
        return sorted(explicit | set(self.review_entities), key=lambda item: item.value)

    def to_yaml_dict(self) -> dict:
        return self.model_dump(mode="json", exclude_none=True)


def policy_from_dict(data: dict) -> Policy:
    try:
        return Policy.model_validate(data)
    except Exception as exc:  # pydantic ValidationError and friends
        raise PolicyError(f"Invalid policy definition: {exc}") from exc
