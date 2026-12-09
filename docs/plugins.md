# Plugins and Custom Detectors

Three extension points, in increasing order of power:

1. **Custom rules** — YAML/JSON patterns, no Python required.
2. **File plugins** — a `.py` file exposing detectors, loaded at runtime.
3. **Entry-point packages** — installable detector packs discoverable via
   `importlib.metadata`.

All three feed the same `BaseDetector` contract, and all three run **in-process**
with full access to the document text. Only load code you trust.

## 1. Custom rules

```yaml
rules:
  - name: employee_id
    entity: EMPLOYEE_ID
    description: Internal employee identifier
    pattern: '\bEMP-\d{6}\b'
    validator: none
    confidence: high
    review_required: false
    label: Employee ID
```

```bash
maskmydocs scan contract.pdf --rules my_rules.yaml
maskmydocs redact contract.pdf --rules rules/ -o contract_clean.pdf
maskmydocs rules my_rules.yaml
```

`--rules` accepts a file or a directory and is repeatable. Loaded rules are
validated eagerly: an invalid regex, an unknown validator or an empty name raises
`DetectionError` before any document is touched.

Fields:

| Field | Default | Notes |
|---|---|---|
| `name` | required | Shown in `Detection.rule` |
| `pattern` | required | Python `re` pattern, searched (not full-matched) |
| `entity` | `CUSTOM` | A built-in `EntityType` name or your own label |
| `description` | `""` | Advisory text, not included in reports' values |
| `validator` | `none` | `none`, `luhn`, `verhoeff`, `aadhaar`, `pan`, `ifsc`, `gstin`, `upi`, `pincode`, `mobile`, `credit_card`, or `regex:<pattern>` |
| `flags` | `""` | Any of `i`, `m`, `s` |
| `confidence` | `medium` | `high`/`medium`/`low`/`review` |
| `review_required` | `false` | Forces human review in the UI |
| `label` | `null` | Text used by the `label` redaction style |

Unknown `entity` names are reported as `CUSTOM` with your `label`, so a pack can
introduce `EMPLOYEE_ID` without changing the core enum.

```python
from maskmydocs import MaskMyDocs

engine = MaskMyDocs(rule_files=["rules/my_rules.yaml"])
engine.scan("contract.pdf").counts_by_type   # {'EMPLOYEE_ID': 3, ...}
```

## 2. File plugins

A plugin module defines `get_detectors()` returning one detector or a list, or a
`DETECTORS` list.

```python
# plugins/badge_detector.py
import re

from maskmydocs.detectors.base import BaseDetector
from maskmydocs.models.entities import Confidence, EntityType


class BadgeDetector(BaseDetector):
    name = "badge_detector"
    method = "custom_rule"
    entities = {EntityType.CUSTOM}

    PATTERN = re.compile(r"\bBADGE-[A-Z]{2}\d{5}\b")

    def analyze(self, unit, *, builder):
        found = []
        for match in self.PATTERN.finditer(unit.text):
            found.append(
                builder.make(
                    unit,
                    EntityType.CUSTOM,
                    match.group(0),
                    match.start(),
                    match.end(),
                    rule="badge_id",
                    confidence=Confidence.HIGH,
                    method="custom_rule",
                    label="Badge",
                )
            )
        return found


def get_detectors():
    return [BadgeDetector()]
```

Load it explicitly:

```python
MaskMyDocs(plugin_paths=["plugins/"])
```

or by environment variable (path-separator separated):

```bash
export MASKMYDOCS_PLUGIN_PATH=./plugins:/opt/company/maskmydocs-plugins
maskmydocs scan badge.pdf
```

A file that neither defines `get_detectors()` nor `DETECTORS` raises
`DetectionError` instead of being silently skipped.

### The detector contract

| Member | Meaning |
|---|---|
| `name` | Identifier used in warnings and logs |
| `method` | Value copied to `Detection.method` |
| `entities` | Set of `EntityType` the detector can emit (used for selection) |
| `analyze(unit, *, builder)` | Return `Detection` objects for one `TextUnit` |
| `analyze_all(units)` | Provided by the base class; calls `analyze` per unit |

`builder.make(unit, entity, value, start, end, ...)` fills in page, unit index and
a default bounding box, and returns a `Detection`. Pass `rule`, `confidence`,
`review_required`, `context` and `label` as needed. Offsets must be relative to
`unit.text`; returning a value that does not match its offsets will break
resolved-value verification.

A detector that raises is isolated: the scanner records
`Detector <name> failed: <message>` as a warning and continues with the others.
It does not crash the scan and does not mark it `passed`.

## 3. Entry-point packages

Publish a detector pack as a normal Python package:

```toml
[project]
name = "maskmydocs-pack-healthcare"
dependencies = ["maskmydocs>=0.9"]

[project.entry-points."maskmydocs.detectors"]
healthcare = "maskmydocs_pack_healthcare:get_detectors"
```

After `pip install`, every `MaskMyDocs()` instance picks it up. Entry points that
fail to load raise `DetectionError` naming the entry point — a broken plugin is
not silently ignored.

Publishing a pack is how the planned regional packs (US, EU, healthcare,
financial) are meant to ship: an installable package that depends on
`maskmydocs`, not a fork of it.

## Plugin design guidance

- **Return candidates, not verdicts.** Set `review_required=True` for anything
  that is not structurally certain.
- **Never log values.** Use counts and rule names.
- **Keep it deterministic.** No network calls, no clock-dependent behaviour, no
  random sampling — regression tests must be reproducible.
- **Respect units.** One `TextUnit` at a time; do not re-scan the whole document
  inside `analyze`.
- **Validate before you match.** A checksum reduces false positives far more than
  a fancier regex does.
- **Ship tests with synthetic values only.**

## Testing a plugin

```python
from maskmydocs import MaskMyDocs

engine = MaskMyDocs(plugin_paths=["plugins/"])
result = engine.scan("tests/fixtures/badge.pdf")
assert "Badge" in {d.label for d in result.detections}
assert all(d.entity_type.value == "CUSTOM" for d in result.detections if d.label == "Badge")
```

Add a case to `tests/regression/` so a future release cannot quietly stop
matching your identifiers.
