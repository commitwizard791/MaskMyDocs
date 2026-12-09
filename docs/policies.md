# Policies

A policy maps each entity type to an action, so the same intent ("share a
resume") produces the same result every time instead of a per-document click
fest.

## Actions

| Action | Effect |
|---|---|
| `redact` | Selected, then replaced using the style (default `black_box`) |
| `preserve` | Left untouched and reported as preserved |
| `review` | Not redacted automatically; counted as requiring human review |
| `pseudonymize` | Replaced with a stable synthetic label (`PERSON_001`) |
| `mask` | Replaced with a partial mask that keeps a short suffix |

A policy also has a `default_action` for entity types it does not mention.
`preserve` as the default is what lets a resume policy keep skills and history
while hiding contact details.

## Built-in policies

| Name | Default | Intent |
|---|---|---|
| `resume_sharing` | preserve | Hide email, phone, address, Aadhaar, PAN, passport, licence, voter ID; review DOB and usernames; keep skills, employers, URLs, names |
| `invoice_sharing` | preserve | Hide bank account, IFSC, UPI, card, phone, email, address, Aadhaar, PAN; keep company, GSTIN, invoice date |
| `identity_document` | redact | Redact every detected entity |
| `bank_statement` | redact | Remove account/card/contact data; pseudonymize names; keep organisation and transaction dates |
| `legal_document` | redact | Pseudonymize people; remove contact and identity numbers; keep organisations |
| `healthcare` | redact | Pseudonymize patients; remove contact, identity and payment data; keep organisations |
| `strict` | redact | Every entity, black boxes — the cautious default for unknown documents |
| `minimal` | preserve | Only high-risk identity and financial identifiers; contact details go to review |

```bash
maskmydocs policies                  # list them
maskmydocs redact resume.docx --policy resume_sharing
maskmydocs batch ./inbox --policy invoice_sharing --output-dir ./out
```

```python
from maskmydocs import MaskMyDocs

engine = MaskMyDocs()
engine.redact("resume.docx", "resume_shared.docx", policy="resume_sharing")
engine.get_policy("resume_sharing").redactable()
```

## Which entities a policy keeps

`Policy` exposes the resolved sets so you can audit a policy before using it:

```python
policy = MaskMyDocs.get_policy("invoice_sharing")
policy.redactable()   # entities that will be removed
policy.preserved()    # entities deliberately kept
policy.reviewed()     # entities flagged for a human
policy.action_for(EntityType.GSTIN)   # PolicyAction.PRESERVE
```

Preserved and review entities are excluded from the operation list and reported
in the result, so "the policy kept my client's name" is visible in the output
rather than inferred.

## Custom policies

```yaml
name: research_dataset_sharing
description: Share interview transcripts without identifying participants.
applies_to: [transcript]
default_action: preserve
rules:
  - entity_type: PERSON
    action: pseudonymize
  - entity_type: EMAIL
    action: redact
  - entity_type: PHONE
    action: redact
  - entity_type: ORGANIZATION
    action: preserve
    note: Institution names are needed for reproducibility.
  - entity_type: DATE_OF_BIRTH
    action: review
```

Validate before use:

```bash
maskmydocs policies-from-file my_policy.yaml
```

A single file holds a single policy. Loading fails with `PolicyError` when the
name is empty, an entity type is unknown, or an action is not one of the five
above — there is no silent fallback to "redact everything".

The same schema is available programmatically:

```python
from maskmydocs.models.policy import Policy, PolicyAction, PolicyRule
from maskmydocs.models.entities import EntityType, RedactionStyle

policy = Policy(
    name="contracts",
    default_action=PolicyAction.REDACT,
    rules=[
        PolicyRule(entity_type=EntityType.PERSON, action=PolicyAction.PSEUDONYMIZE),
        PolicyRule(
            entity_type=EntityType.EMAIL,
            action=PolicyAction.MASK,
            style=RedactionStyle.PARTIAL_MASK,
        ),
        PolicyRule(entity_type=EntityType.ORGANIZATION, action=PolicyAction.PRESERVE),
    ],
)
MaskMyDocs().redact("contract.pdf", "contract_shared.pdf", policy=policy)
```

## Per-entity styles

A rule may pin a style, which overrides the call-level `style=` for that entity:

```yaml
rules:
  - entity_type: PERSON
    action: pseudonymize
  - entity_type: CREDIT_CARD
    action: redact
    style: black_box
  - entity_type: EMAIL
    action: mask
    style: partial_mask
```

Where rules disagree, the redactor picks the dominant style for the document
operation and applies per-entity overrides where the format supports it. The
result records the style actually used.

## Combining with entity filters

`entities=` and `policy=` compose: the entity filter removes candidates first,
then the policy decides the action for what remains. `entities=` can never
*force* redaction of something the policy preserves — use `style` or a policy
without that rule instead.

## Design notes

- Policies never change detection. A preserved entity is still detected and
  still appears in counts, so a report cannot be made to look cleaner by
  loosening a policy.
- `review` is not a soft "redact". Review entities are excluded from operations;
  if you want them redacted, change the action.
- Built-in policies are defined in code so a packaging error cannot silently
  change redaction behaviour. YAML policies are opt-in and validated.
