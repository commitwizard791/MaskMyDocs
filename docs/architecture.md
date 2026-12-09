# Architecture

MaskMyDocs is a layered Python library with thin interfaces on top. Every layer
is importable on its own and is covered by tests, so a detector, processor or
verifier can be replaced without touching the CLI, API or UI.

```text
Interfaces        CLI (Typer) · REST API (FastAPI) · Review UI (Streamlit) · Python SDK
                  └──────────────────────── MaskMyDocs facade ───────────────────────┐
Orchestration     pipeline.py: scan → select → redact → verify → passport            │
Verification      verifier.py: residual values, metadata, hidden content, page count │
Transformation    redactor.py + processors/{pdf,image,docx,text,spreadsheet}         │
Policy & audit    privacy/{policies,audit,metadata,hidden_content,barcode}           │
Detection         detectors/{regex,heuristics,contextual,custom,india,ner,presidio}  │
Extraction        processors/{pdf,image,docx,text,spreadsheet} + ocr.py              │
Models            models/{document,entities,policy,results}                          │
```

## Layers

### 1. Input and validation

`processors.get_processor()` maps a suffix to a processor and rejects unknown
formats with a `DocumentError`. `ProcessorOptions` carries the limits that every
processor honours: maximum file size (`max_file_size_mb`), maximum page count
(`max_pages`), OCR switch, OCR language list and render DPI. The processors
check size and page count *after* opening, because page count is only known
once the container is parsed.

### 2. Extraction

Each processor turns a file into an `ExtractedDocument`:

```python
ExtractedDocument(
    path, format, page_count, text_source, ocr_used, units: list[TextUnit], ...
)
```

A `TextUnit` is the smallest addressable piece of text — a PDF text block, a
DOCX paragraph, a spreadsheet cell, a text line — and carries its page number,
source index and, where available, a bounding box. Units are what detectors see;
this keeps detection independent of file format and makes coordinates available
for page-level redaction.

`text_source` records the honest provenance of the text: `native` (an embedded
text layer), `ocr` (produced by OCR) or `none` (nothing extractable). Verification
and the privacy assessment read this field, so a document with no text layer is
never reported as fully checked.

### 3. Detection

Detectors implement `BaseDetector.analyze(unit, builder)` and return `Detection`
objects created through a `DetectionBuilder`, which assigns page/offsets/bbox and
normalises overlapping spans. `detectors/registry.build_detectors()` assembles
the pipeline:

| Detector | Method label | Purpose |
|---|---|---|
| `regex` | `regex` | Structural patterns (email, phone, PAN, IFSC, URLs, IPs…) |
| `india` | `regex` + validator | Aadhaar/PAN/GSTIN/UPI/EPIC/passport/licence/vehicle/PIN |
| `heuristics` | `heuristic` | Names, addresses, organisations from layout and capitalisation |
| `contextual` | `contextual` | Promotes or demotes candidates using nearby labels |
| `custom` | `custom_rule` | YAML/JSON rules supplied by users |
| `ner` (optional) | `ner` | spaCy `PERSON`/`ORG`/`GPE`/`LOC` entities, local inference |
| `presidio` (optional) | `presidio` | Microsoft Presidio recognizers, if installed |
| plugins | plugin-defined | Third-party detectors via entry points or files |

Overlaps are resolved by specificity: a validated Aadhaar span wins over a
generic 12-digit IBAN candidate. Every surviving detection keeps the rule name
and method that produced it, which is what makes detection explainable.

### 4. Selection and policy

`Redactor.select()` turns detections into `RedactionOperation` objects. It
applies, in order:

1. the entity filter (`entities=` on the SDK, `--entities` on the CLI),
2. the policy, if one is given (`redact` / `preserve` / `review` / `pseudonymize`
   / `mask` per entity type, plus a default action),
3. the redaction style, per entity rule or the call-level default.

Preserved and review-only entities are dropped from the operation list and
reported back, so a policy never hides what it chose to keep.

### 5. Transformation

Processors own the file-format mechanics of removal (see
[redaction-and-verification.md](redaction-and-verification.md)). The pipeline
passes a format-agnostic list of `(page, bbox, replacement, style, expected_text)`
operations and receives an `Outcome` with per-operation success flags, the
sanitised metadata flag and warnings.

### 6. Verification

`verify_output()` re-opens the exported file, re-extracts text and metadata, and
checks residual values, hidden structures and page count. It never trusts the
redaction step: it treats the output as an untrusted document.

### 7. Reporting

`privacy/audit.py` builds the `PrivacyAssessment`, `PrivacyPassport` and
`RiskReport`. All three are constructed from counts and check outcomes only —
`Detection.value` is never copied into a report, and `Detection.public_dict()`
is the single serialisation path used by the CLI, API and UI.

## The facade

`MaskMyDocs` (`core/pipeline.py`) is the only stateful object most callers need:

```python
engine = MaskMyDocs(entities=["contact", "india"], min_confidence="low")
engine.scan("a.pdf")            # ScanResult
engine.redact("a.pdf", "b.pdf") # RedactionResult (verification + passport)
engine.verify("b.pdf", "a.pdf") # VerificationReport
engine.inspect("a.pdf")         # RiskReport
engine.batch("docs/")           # BatchResult
engine.policies()               # built-in policy catalogue
```

One instance keeps one `Pseudonymizer`, so `PERSON_001` means the same person
across every document that instance processes. Instances are **not**
thread-safe; create one per worker thread or process.

## Design decisions worth knowing

**Why processors instead of one big redactor.** Redaction correctness is
format-specific: PDF needs content-stream surgery, DOCX needs run-preserving
text replacement plus OPC part stripping, XLSX needs cell rewrites plus hidden
sheet handling. Centralising that in one module produced conditional spaghetti;
one processor per format keeps each risk area small and testable.

**Why policies live in Python.** Built-in policies are constructed in
`privacy/policies.py` rather than loaded from packaged YAML. A missing or
partially installed data file would otherwise change redaction behaviour at
runtime; user-supplied YAML is still supported for custom policies.

**Why confidence is categorical.** `high`/`medium`/`low`/`review` are review
classes, not calibrated probabilities. Turning a regex match into "0.87
confidence" would imply a statistical claim the project cannot support.

**Why verification has five statuses.** `passed`/`failed`/`incomplete`/
`manual_review`/`unsupported` let the tool say "I could not check this" instead
of collapsing everything into a boolean. A redacted scan with no text layer is
`manual_review`, not `passed`.

**Why no network code.** The core package imports no HTTP client. Plugins and
the optional NER/Presidio adapters run in-process. `local_only` is recorded in
settings and surfaced by `/health`; the library does not phone home in any
configuration.

## Extending

| Goal | Where to start |
|---|---|
| New entity pattern | `detectors/custom.py` (YAML rule) or a new `BaseDetector` |
| New file format | `processors/` — implement `BaseProcessor` (`extract`, `redact`, `metadata`) |
| New policy | `privacy/policies.py` or YAML via `load_policy_file` |
| New verification check | `core/verifier.py` — append a `VerificationCheck` and status logic |
| New interface | Depend on `MaskMyDocs` only, never on processors directly |

See [plugins.md](plugins.md) for the detector plugin contract.
