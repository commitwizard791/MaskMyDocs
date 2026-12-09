"""Built-in Smart Privacy Policies and YAML loading."""

from __future__ import annotations

from pathlib import Path

import yaml

from maskmydocs.errors import PolicyError
from maskmydocs.models.entities import EntityType, RedactionStyle
from maskmydocs.models.policy import Policy, PolicyAction, PolicyRule, policy_from_dict

_ALL = list(EntityType)


def _rule(entity: EntityType, action: PolicyAction = PolicyAction.REDACT, style=None) -> PolicyRule:
    return PolicyRule(entity_type=entity, action=action, style=style)


BUILTIN_POLICIES: dict[str, Policy] = {
    "resume_sharing": Policy(
        name="resume_sharing",
        description=(
            "Hide contact details and identity numbers from a resume while keeping "
            "skills, qualifications and employment history intact."
        ),
        applies_to=["resume"],
        default_action=PolicyAction.PRESERVE,
        rules=[
            _rule(EntityType.EMAIL),
            _rule(EntityType.PHONE),
            _rule(EntityType.IN_MOBILE),
            _rule(EntityType.ADDRESS),
            _rule(EntityType.DATE_OF_BIRTH, PolicyAction.REVIEW),
            _rule(EntityType.AADHAAR),
            _rule(EntityType.PAN),
            _rule(EntityType.IN_PASSPORT),
            _rule(EntityType.DRIVING_LICENCE),
            _rule(EntityType.VOTER_ID),
            _rule(EntityType.USERNAME, PolicyAction.REVIEW),
            _rule(EntityType.URL, PolicyAction.PRESERVE),
            _rule(EntityType.ORGANIZATION, PolicyAction.PRESERVE),
            _rule(EntityType.PERSON, PolicyAction.PRESERVE),
        ],
    ),
    "invoice_sharing": Policy(
        name="invoice_sharing",
        description=(
            "Remove payment identifiers and contact details from an invoice while "
            "preserving the company name and invoice date."
        ),
        applies_to=["invoice"],
        default_action=PolicyAction.PRESERVE,
        rules=[
            _rule(EntityType.BANK_ACCOUNT),
            _rule(EntityType.IN_BANK_ACCOUNT),
            _rule(EntityType.IFSC),
            _rule(EntityType.UPI_ID),
            _rule(EntityType.CREDIT_CARD),
            _rule(EntityType.PHONE),
            _rule(EntityType.IN_MOBILE),
            _rule(EntityType.EMAIL),
            _rule(EntityType.ADDRESS),
            _rule(EntityType.AADHAAR),
            _rule(EntityType.PAN),
            _rule(EntityType.GSTIN, PolicyAction.PRESERVE),
            _rule(EntityType.ORGANIZATION, PolicyAction.PRESERVE),
            _rule(EntityType.DATE_OF_BIRTH, PolicyAction.PRESERVE),
        ],
    ),
    "identity_document": Policy(
        name="identity_document",
        description="Redact every detected identifier on a scanned identity document.",
        applies_to=["identity_document"],
        default_action=PolicyAction.REDACT,
        rules=[_rule(entity) for entity in _ALL],
    ),
    "bank_statement": Policy(
        name="bank_statement",
        description="Remove account, card and contact data from statements.",
        applies_to=["bank_statement"],
        default_action=PolicyAction.REDACT,
        rules=[
            _rule(EntityType.IN_BANK_ACCOUNT),
            _rule(EntityType.BANK_ACCOUNT),
            _rule(EntityType.IFSC),
            _rule(EntityType.UPI_ID),
            _rule(EntityType.CREDIT_CARD),
            _rule(EntityType.AADHAAR),
            _rule(EntityType.PAN),
            _rule(EntityType.EMAIL),
            _rule(EntityType.PHONE),
            _rule(EntityType.IN_MOBILE),
            _rule(EntityType.ADDRESS),
            _rule(EntityType.PERSON, PolicyAction.PSEUDONYMIZE),
            _rule(EntityType.ORGANIZATION, PolicyAction.PRESERVE),
            _rule(EntityType.DATE_OF_BIRTH, PolicyAction.PRESERVE),
        ],
    ),
    "legal_document": Policy(
        name="legal_document",
        description="Redact personal and contact data, preserve organizational references.",
        applies_to=["legal_document"],
        default_action=PolicyAction.REDACT,
        rules=[
            _rule(EntityType.PERSON, PolicyAction.PSEUDONYMIZE),
            _rule(EntityType.EMAIL),
            _rule(EntityType.PHONE),
            _rule(EntityType.IN_MOBILE),
            _rule(EntityType.ADDRESS),
            _rule(EntityType.AADHAAR),
            _rule(EntityType.PAN),
            _rule(EntityType.ORGANIZATION, PolicyAction.PRESERVE),
        ],
    ),
    "healthcare": Policy(
        name="healthcare",
        description="Remove patient identifiers and contact data from clinical documents.",
        applies_to=["medical_document"],
        default_action=PolicyAction.REDACT,
        rules=[
            _rule(EntityType.PERSON, PolicyAction.PSEUDONYMIZE),
            _rule(EntityType.EMAIL),
            _rule(EntityType.PHONE),
            _rule(EntityType.IN_MOBILE),
            _rule(EntityType.ADDRESS),
            _rule(EntityType.AADHAAR),
            _rule(EntityType.PAN),
            _rule(EntityType.BANK_ACCOUNT),
            _rule(EntityType.IN_BANK_ACCOUNT),
            _rule(EntityType.ORGANIZATION, PolicyAction.PRESERVE),
        ],
    ),
    "strict": Policy(
        name="strict",
        description="Redact every detected entity with black boxes. Use for maximum caution.",
        default_action=PolicyAction.REDACT,
        rules=[_rule(entity) for entity in _ALL],
    ),
    "minimal": Policy(
        name="minimal",
        description=(
            "Redact only high-risk identity and financial identifiers, leaving contact "
            "details to manual review."
        ),
        default_action=PolicyAction.PRESERVE,
        rules=[
            _rule(EntityType.AADHAAR, style=RedactionStyle.BLACK_BOX),
            _rule(EntityType.PAN),
            _rule(EntityType.IN_PASSPORT),
            _rule(EntityType.PASSPORT),
            _rule(EntityType.DRIVING_LICENCE),
            _rule(EntityType.VOTER_ID),
            _rule(EntityType.CREDIT_CARD),
            _rule(EntityType.BANK_ACCOUNT),
            _rule(EntityType.IN_BANK_ACCOUNT),
            _rule(EntityType.IFSC),
            _rule(EntityType.UPI_ID),
            _rule(EntityType.SSN),
            _rule(EntityType.EMAIL, PolicyAction.REVIEW),
            _rule(EntityType.PHONE, PolicyAction.REVIEW),
            _rule(EntityType.IN_MOBILE, PolicyAction.REVIEW),
        ],
    ),
}


def get_policy(name: str) -> Policy:
    if name in BUILTIN_POLICIES:
        return BUILTIN_POLICIES[name]
    raise PolicyError(
        f"Unknown policy {name!r}. Available: {', '.join(sorted(BUILTIN_POLICIES))}"
    )


def load_policy_file(path: str | Path) -> Policy:
    policy_path = Path(path)
    if not policy_path.exists():
        raise PolicyError(f"Policy file not found: {policy_path}")
    try:
        data = yaml.safe_load(policy_path.read_text(encoding="utf-8")) or {}
    except Exception as exc:
        raise PolicyError(f"Could not parse policy file {policy_path}: {exc}") from exc
    if isinstance(data, dict) and "name" not in data and "policies" in data:
        raise PolicyError("Policy files must contain a single policy definition")
    return policy_from_dict(data)


def load_policies_directory(directory: str | Path) -> dict[str, Policy]:
    policies: dict[str, Policy] = {}
    for file in sorted(Path(directory).glob("*.y*ml")):
        policy = load_policy_file(file)
        policies[policy.name] = policy
    return policies


def list_policies() -> dict[str, Policy]:
    return dict(BUILTIN_POLICIES)
