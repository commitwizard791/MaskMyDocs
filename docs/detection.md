# Detection

MaskMyDocs reports **candidates**, not confirmed facts. A pattern match shows
that a span *looks like* an email address or an Aadhaar number; it does not show
that the value is real, valid, or belongs to the person named in the document.
Checksums validate format only.

## Entities

| Entity | Group | Detection basis |
|---|---|---|
| `EMAIL` | contact | RFC-shaped local@domain pattern |
| `PHONE` | contact | International, US and Indian formats |
| `IN_MOBILE` | contact / india | 10-digit and `+91` Indian mobiles, spaced or not |
| `ADDRESS` | contact | Heuristic: street/locality keywords, PIN codes, multi-token layout |
| `URL` | contact | Scheme and bare-domain patterns |
| `USERNAME` | contact / identity | Contextual handles (`@name`, "username:") |
| `PERSON` | identity | Heuristic capitalisation/name lists, optional spaCy NER |
| `DATE_OF_BIRTH` | identity | Date patterns near birth-related labels |
| `GOVERNMENT_ID` | identity | Generic government-ID labels |
| `PASSPORT` | identity | Generic passport formats |
| `SSN` | identity | US SSN format |
| `CREDIT_CARD` | financial | 13–19 digits with separators + Luhn |
| `BANK_ACCOUNT` | financial | Context-aware account-number candidates |
| `IBAN` | financial | Country prefix + mod-97 check |
| `IP_ADDRESS` | — | IPv4/IPv6 patterns |
| `ORGANIZATION` | — | Heuristic suffixes (Ltd, Pvt, Inc, LLP…), optional NER |
| `OTP` | — | Short numeric codes near OTP/verification labels |
| `AADHAAR` | india | 12 digits (optionally grouped) + Verhoeff checksum |
| `PAN` | india | `AAAAA9999A` + holder-type letter validation |
| `IFSC` | india | `AAAA0XXXXXX` bank-branch format |
| `UPI_ID` | india | Handle pattern, excluding ordinary email domains |
| `GSTIN` | india | State code + PAN block + mod-36 checksum |
| `VOTER_ID` | india | EPIC format candidates |
| `IN_PASSPORT` | india | Indian passport format candidates |
| `DRIVING_LICENCE` | india | State-prefixed licence patterns |
| `VEHICLE_REG` | india | Registration-number patterns |
| `IN_BANK_ACCOUNT` | india | Context-aware Indian account numbers |
| `IN_PINCODE` | india | Six-digit PIN codes near address context |
| `CUSTOM` | — | Your rules; the rule's `label` is reported |

Groups can be selected instead of individual entities: `contact`, `identity`,
`financial`, `india`, `all`.

## Detection methods

Every detection carries `method` and `rule` so you can see *why* it matched:

| Method | Produced by | Notes |
|---|---|---|
| `regex` | `detectors/regex.py`, `detectors/india/` | Fast, deterministic, format-only |
| `heuristic` | `detectors/heuristics.py` | Names, addresses, organisations from structure |
| `contextual` | `detectors/contextual.py` | Adjusts confidence using neighbouring labels |
| `custom_rule` | `detectors/custom.py` | Your YAML/JSON rules |
| `ner` | `detectors/ner.py` | spaCy, local model, optional |
| `presidio` | `detectors/presidio_adapter.py` | Microsoft Presidio recognizers, optional |
| plugin-defined | installed plugins | Community detectors |

### Regex and validators

Patterns are anchored on word boundaries and avoid catastrophic backtracking
(no nested quantifiers over large alternations). Identifiers are validated
after matching:

- **Aadhaar** — 12 digits, first digit 2–9, Verhoeff checksum.
- **PAN** — five letters, four digits, one letter, with a valid holder-type
  letter (P, C, H, F, A, T, B, L, J, G).
- **GSTIN** — 15 characters, valid state code, embedded PAN, mod-36 checksum.
- **Credit card** — Luhn, applied to the digit string with separators removed.
- **IBAN** — length and mod-97.
- **IFSC / UPI / PIN / vehicle / licence** — structural rules, no checksum.

A failed checksum does not silently become a "maybe": the candidate is dropped
and the surrounding context is not allowed to promote it. This prevents an
arbitrary 12-digit invoice number from being reported as an Aadhaar number.

### Context

`detectors/contextual.py` looks at the text surrounding a candidate within its
unit. Labels such as "Aadhaar", "PAN", "mobile", "account no", "date of birth"
and "OTP" raise confidence one class; contradictory context lowers it. Context
never overrides a failed checksum.

### Names, addresses and organisations

These are the least reliable categories, so they are deliberately conservative:

- Name candidates come from title case runs of 2–4 tokens, honourifics
  (Mr/Mrs/Dr/Shri/Smt) and a small name lexicon; all-caps headings and known
  document labels are excluded.
- Addresses require a street/locality keyword or a PIN code plus adjoining
  tokens; a bare PIN code is reported as `IN_PINCODE`.
- Organisations require a legal suffix or a context label ("Company:").

If you need better recall for names, enable the NER adapter
(`pip install "maskmydocs[ner]"`, then `enable_ner=True`); the model runs
locally and adds `PERSON`/`ORG`/`GPE`/`LOC` candidates. It is off by default
because it adds a large download and slower scans.

## Confidence classes

| Class | Meaning | Typical source |
|---|---|---|
| `high` | Structurally unambiguous and (where available) checksum-valid | Email with valid domain, Luhn-valid card, Verhoeff-valid Aadhaar |
| `medium` | Strong pattern, no verification possible | IFSC, UPI handle, phone number |
| `low` | Weak or ambiguous pattern | Bare numeric account candidates, partial names |
| `review` | Detected but should be judged by a human | Heuristic names, addresses, OTPs |

`min_confidence` filters the pipeline: `review` (default) keeps everything,
`low` drops `review`, `medium` keeps `medium`+`high`, `high` keeps only `high`.
`review_required` is set independently and is what the UI and `--fail-on-review`
look at.

**These are not probabilities.** There is no calibration dataset behind them and
no claim that `high` means "95% likely to be PII".

## Custom rules

```yaml
rules:
  - name: employee_id
    entity: EMPLOYEE_ID          # unknown names are reported as CUSTOM
    description: Internal employee identifier
    pattern: '\bEMP-\d{6}\b'
    validator: none              # or luhn/aadhaar/pan/gstin/ifsc/upi/regex:<pattern>
    flags: i
    confidence: high
    review_required: false
    label: Employee ID
```

```bash
maskmydocs scan contract.pdf --rules my_rules.yaml
maskmydocs rules my_rules.yaml          # validate without scanning
```

Rules are validated at load time: a bad regex or unknown validator fails fast
with `DetectionError` rather than silently never matching. See
[plugins.md](plugins.md) for programmatic detectors.

## Barcodes and QR codes

`inspect_barcodes()` decodes raster images when the optional `pyzbar` backend is
installed and reports payloads as findings. QR payloads frequently contain UPI
handles or URLs, which is why they are surfaced in the Risk Inspector. Decoding
is not available for PDF-embedded images in this release; the inspector says so
in `warnings` rather than implying a clean result.

## Known limits

- **Scanned documents need OCR.** Without an OCR engine the text source is
  `none` and no entities are reported. That is an empty result, not a safe
  result — see [redaction-and-verification.md](redaction-and-verification.md).
- **Multilingual OCR is untested here.** Language codes are passed through to
  Tesseract, but only English was exercised in this repository; Indic-script
  accuracy depends on the installed language packs and scan quality.
- **Names in Indic scripts** are not detected by the heuristic path.
- **Tables and forms** are read as text; column relationships are not
  reconstructed.
- **Adversarial documents** (text rendered as curves, white-on-white text,
  steganography) are out of scope for detection.
- **No document classification yet.** Policies must be chosen explicitly;
  automatic `applies_to` matching is on the roadmap.

## Tuning the scan

```python
MaskMyDocs(
    entities=["contact", "india"],   # narrow the surface
    min_confidence="low",            # more candidates, more noise
    enable_heuristics=False,         # patterns only
    enable_ner=True,                 # local spaCy model, if installed
    rule_files=["rules/"],           # your own identifiers
)
```

For high-stakes work, scan with `min_confidence="review"`, read the review
panel, and prefer redacting too much over too little.
