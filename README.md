# MaskMyDocs

**Your Documents. Your Privacy. Your Control.**

An offline-first, open-source document privacy toolkit to **detect, review and
permanently redact** sensitive information from PDFs, images, DOCX, spreadsheets
and text files — with a local-only default, a Python SDK, a CLI, a REST API and
a review UI.

[![Open in Streamlit](https://static.streamlit.io/badges/streamlit_badge_black_white.svg)](https://maskmydocs-app.streamlit.app/)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)
[![Tests](https://img.shields.io/badge/tests-90%20passing-brightgreen.svg)](#development)
[![Status: beta](https://img.shields.io/badge/status-beta-orange.svg)](#project-status)

> **Beta software.** Detection is advisory. No automated tool can guarantee that
> every sensitive value was found. Always review sanitized documents before
> sharing them.

**Live demo:** [maskmydocs-app.streamlit.app](https://maskmydocs-app.streamlit.app/).
The demo runs on a remote server, so try it with the files in
[`examples/sample_documents`](examples/sample_documents), not real documents.
For real files, install MaskMyDocs locally so nothing leaves your machine.

![A synthetic invoice before and after MaskMyDocs: email, mobile, address, Aadhaar, PAN, GSTIN, IFSC, UPI, account number, card and date of birth are permanently removed](https://raw.githubusercontent.com/commitwizard791/-MaskMyDocs/main/docs/images/before-after.png)

<sub>All values in the sample are synthetic. See more in [Screenshots](#screenshots).</sub>

---

## Why MaskMyDocs

Documents leak. Resumes carry phone numbers, invoices carry bank details,
certificates carry Aadhaar and PAN numbers, scanned forms carry signatures and
hidden metadata. Most "redaction" tools draw a black rectangle and leave the
original text underneath. Most online tools upload your document first.

MaskMyDocs does the opposite:

- **Local-first by default.** No cloud APIs, no telemetry, no uploads.
- **Real removal.** PDF text is deleted from the content stream, not covered.
  Scanned pages are rasterised so redacted pixels no longer exist.
- **India-aware detection.** Aadhaar (Verhoeff), PAN, GSTIN (checksum), IFSC,
  UPI, voter ID, driving licence, vehicle registration, PIN codes and more.
- **Review-oriented.** Confidence classes, explainability fields and a
  human-in-the-loop UI instead of false certainty.
- **Verifiable.** Every export can be re-opened, re-scanned and checked, and
  produces a machine-readable **Privacy Passport** with no source values.
- **Developer-first.** Python SDK, CLI, JSON output, REST API, plugins, custom
  rules and Docker.

## How it works

```text
Import → validate format → extract text (native or local OCR)
      → detect candidates (patterns, validators, context, optional NLP)
      → review & choose policy
      → permanent redaction + metadata/hidden-content sanitization
      → re-open, extract and verify the export
      → Privacy Passport + optional Markdown report
```

## Project status

| Capability | Status |
|---|---|
| PDF text extraction, OCR fallback, permanent redaction | ✅ implemented and tested |
| PNG/JPEG/TIFF/BMP/WebP redaction (box, blur, pixelate) | ✅ implemented and tested |
| DOCX text/table/header redaction + package sanitization | ✅ implemented and tested |
| TXT/Markdown, CSV/TSV, XLSX/XLSM redaction | ✅ implemented and tested |
| General PII (email, phone, cards, IP, URLs, DOB, names, addresses) | ✅ implemented and tested |
| Indian PII pack with checksum validators | ✅ implemented and tested |
| Context-aware detection, confidence classes, explainability | ✅ implemented and tested |
| Custom rules (YAML/JSON) and detector plugins | ✅ implemented and tested |
| Metadata sanitization + hidden-content inspection | ✅ implemented and tested |
| Output verification + Privacy Passport + risk inspector | ✅ implemented and tested |
| Policies, pseudonymization, encrypted vault, batch | ✅ implemented and tested |
| CLI, Python SDK, REST API, Streamlit UI | ✅ implemented and tested |
| Tesseract OCR | ✅ supported; requires the system binary (not installed in CI) |
| spaCy / Presidio adapters | ⚙️ adapters included, optional extras not installed by default |
| QR/barcode inspection | ⚙️ optional `pyzbar` backend, degrades with a warning |
| PPTX, ZIP batches, document classification/matching, webhooks | 🗺️ roadmap (see [ROADMAP.md](ROADMAP.md)) |

## Install

```bash
pip install maskmydocs            # core: PDF, images, DOCX, CSV, XLSX, TXT
pip install "maskmydocs[api]"     # + FastAPI service
pip install "maskmydocs[ui]"      # + Streamlit review UI
pip install "maskmydocs[ocr]"     # + pytesseract (also install Tesseract itself)
pip install "maskmydocs[ner]"     # + spaCy local NER
pip install "maskmydocs[all]"     # everything above
```

Tesseract system packages:

```bash
# Debian/Ubuntu
sudo apt-get install tesseract-ocr tesseract-ocr-eng
# macOS
brew install tesseract
# Windows: install the UB-Mannheim Tesseract build and add it to PATH
```

## 60-second demo

```bash
maskmydocs scan invoice.pdf
maskmydocs redact invoice.pdf -o invoice_clean.pdf --passport passport.json
maskmydocs verify invoice_clean.pdf --source invoice.pdf
maskmydocs inspect invoice.pdf
```

```text
Document : invoice.pdf (pdf)
Pages    : 1
Text     : native
Found    : 10 candidate(s)
  - AADHAAR             1
  - ADDRESS             1
  - EMAIL               1
  - GSTIN               1
  ...
Privacy  : review_required
```

## Python SDK

```python
from maskmydocs import MaskMyDocs

scanner = MaskMyDocs()
result = scanner.scan("document.pdf")

for detection in result.detections:
    print(detection.entity_type.value, detection.masked_value(), detection.confidence.value)

scanner.redact(
    "document.pdf",
    "output.pdf",
    entities=["EMAIL", "PHONE", "PAN"],
    style="black_box",
)
```

Policies keep the interesting content:

```python
scanner.redact("resume.docx", "resume_shared.docx", policy="resume_sharing")
```

Reusable, review-friendly objects:

```python
scan = scanner.scan("invoice.pdf")
print(scan.privacy.readiness)          # "review_required"
print(scan.counts_by_type)             # {'EMAIL': 1, ...}

redaction = scanner.redact("invoice.pdf", "clean.pdf", scan_result_detections=None)
print(redaction.verification.status)   # "passed"
print(redaction.passport.model_dump_json(indent=2))
```

## CLI

| Command | What it does |
|---|---|
| `maskmydocs scan FILE` | Detect and explain entities (`--json`, `--entities`, `--ocr`, `--rules`) |
| `maskmydocs redact FILE` | Sanitize (`-o`, `--style`, `--policy`, `--passport`, `--report`, `--no-verify`) |
| `maskmydocs verify FILE` | Verify an export (`--source` enables value-level checks) |
| `maskmydocs inspect FILE` | Risk Inspector: text, metadata, hidden content, QR codes (`--fail-on`) |
| `maskmydocs batch DIR` | Sanitize a folder (`--output-dir`, `--recursive`, `--policy`) |
| `maskmydocs report FILE` | Pre-redaction privacy report (Markdown or `--json`) |
| `maskmydocs policies` | List built-in Smart Privacy Policies |
| `maskmydocs rules FILE` | Validate a custom rule file |
| `maskmydocs policies-from-file FILE` | Validate a policy YAML file |

Exit codes: `0` success, `1` verification/risk failure, `2` usage or processing
error, `3` manual review required (`--fail-on-review`).

## REST API

```bash
uvicorn maskmydocs.api.app:app --host 127.0.0.1 --port 8000
```

```bash
curl -s -F "file=@invoice.pdf" http://127.0.0.1:8000/api/v1/scan | jq

curl -s -F "file=@invoice.pdf" -F "policy=invoice_sharing" \
     http://127.0.0.1:8000/api/v1/redact | jq
# → { "entities_redacted": 9, "download_url": "/api/v1/download/<token>", ... }

curl -s -o clean.pdf http://127.0.0.1:8000/api/v1/download/<token>
```

Downloads are single-use and expire after 10 minutes. Set
`MASKMYDOCS_API_KEY` to require an `X-API-Key` header. See
[docs/api.md](docs/api.md).

## Review UI

```bash
streamlit run src/maskmydocs/ui/streamlit_app.py
# or: streamlit run app/streamlit_app.py
```

Upload documents, review masked detections in an editable table, choose a
redaction style, export and download the Privacy Passport. Files are staged in a
temporary directory on the machine running Streamlit.

### Screenshots

**Scan & review:** every candidate is listed with a masked preview, confidence
and the rule that found it. Untick anything you want to keep.

![Scan and review tab listing 11 detections in the sample invoice with masked previews](https://raw.githubusercontent.com/commitwizard791/-MaskMyDocs/main/docs/images/scan-review.png)

**Redact & verify:** the export is re-opened and checked, and a Privacy Passport
is produced without any source values.

![Redaction result with all six verification checks passed and Privacy Passport summary](https://raw.githubusercontent.com/commitwizard791/-MaskMyDocs/main/docs/images/redact-verify.png)

**Risk Inspector:** a quick risk level, entity counts, metadata and hidden
content for any document, without changing it.

![Risk Inspector showing HIGH risk level and entity counts for the sample invoice](https://raw.githubusercontent.com/commitwizard791/-MaskMyDocs/main/docs/images/risk-inspector.png)

## Supported formats

| Format | Extraction | Redaction | Metadata | Hidden content |
|---|---|---|---|---|
| PDF (digital) | native text | text-layer removal | ✅ | annotations, attachments, forms, layers, JS |
| PDF (scanned) | OCR (Tesseract) | page rasterised | ✅ | ✅ |
| PNG / JPG / TIFF / BMP / WebP | OCR | box / blur / pixelate | EXIF stripped | EXIF/GPS/comment |
| DOCX | text, tables, headers | run-preserving replace | core + app props | comments, embeddings, tracked changes |
| TXT / MD / LOG | lines | replace | n/a | n/a |
| CSV / TSV | cells | cell replace | n/a | n/a |
| XLSX / XLSM | cells | cell replace | workbook props | hidden sheets, cell comments |

Unsupported (reported, not silently ignored): PPTX, ZIP, XLS, legacy DOC, RTF,
password-protected PDFs.

## Detection coverage

**General:** email, phone (international/US/Indian), credit cards (Luhn),
IP addresses, URLs, usernames, US SSN, IBAN (mod-97), date of birth (context),
person names (heuristic), addresses (heuristic), organizations (heuristic), OTPs
(context), bank accounts (context).

**India pack:** Aadhaar (12 digits + Verhoeff), PAN (format + holder type), GSTIN
(state code + checksum), IFSC, UPI handle (excluding email domains), Indian
mobile (10-digit and +91 forms, spaced or not), voter ID (EPIC), Indian passport,
driving licence, vehicle registration, PIN code (context), bank account
(context).

Detection method and rule are attached to every finding, along with
`confidence` (`high` / `medium` / `low` / `review`) and a `review_required` flag.
**These are review classes, not calibrated probabilities.** Aadhaar and GSTIN
checksums prove format, not authenticity or ownership.

See [docs/detection.md](docs/detection.md).

## Smart Privacy Policies

Built in: `resume_sharing`, `invoice_sharing`, `identity_document`,
`bank_statement`, `legal_document`, `healthcare`, `strict`, `minimal`.

```bash
maskmydocs redact resume.docx --policy resume_sharing
```

Policies map entity → `redact | preserve | review | pseudonymize | mask`, so you
can hide contact details while preserving skills and employment history. Custom
policies are YAML:

```yaml
name: research_dataset_sharing
default_action: redact
rules:
  - entity_type: PERSON
    action: pseudonymize
  - entity_type: ORGANIZATION
    action: preserve
```

See [docs/policies.md](docs/policies.md) and
[`policies.example.yaml`](src/maskmydocs/data/policies.example.yaml).

## Privacy Passport

Every sanitized document can produce a JSON record that contains counts and
verification outcomes — **never original values**:

```json
{
  "document": "invoice_clean.pdf",
  "scan_status": "completed",
  "entities_detected": 10,
  "entities_redacted": 10,
  "metadata_inspected": true,
  "metadata_sanitized": true,
  "verification_status": "passed",
  "manual_review_required": false,
  "privacy_score": 100,
  "disclaimer": "Automated detection and verification reduce but cannot eliminate the risk..."
}
```

The score is documented as `passed_checks / applicable_checks` and is **not** a
security guarantee. See [docs/redaction-and-verification.md](docs/redaction-and-verification.md).

## Redaction styles

| Style | PDF / image | Text-like formats |
|---|---|---|
| `black_box` (default) | solid black rectangle, content removed | `[REDACTED]` |
| `remove` | white fill, content removed | empty replacement |
| `partial_mask` | `XXXXXXX210` (preserves separators/last 3) | same |
| `label` | `[EMAIL REDACTED]` | same |
| `pseudonym` | `PERSON_001`, consistent per instance | same |
| `blur` / `pixelate` | visual obfuscation only (weaker) | falls back to `[REDACTED]` |

## Verification semantics

| Status | Meaning |
|---|---|
| `passed` | All applicable checks passed; no redacted value found in the output |
| `failed` | A value survived, risky metadata remained, or a high-risk structure was found |
| `manual_review` | Checks passed but a visual/approximate check is required (e.g. OCR) |
| `incomplete` | Verification could not be completed (e.g. no source supplied) |
| `unsupported` | The format cannot be checked automatically (e.g. image without OCR) |

Verification checks the text layer, metadata, hidden structures and page count.
It is **not** a pixel-level or semantic guarantee. A scanned page flattened with
redactions has no text layer, so verification explicitly asks for a visual check.

## Security model

- Documents are processed locally; MaskMyDocs makes no network calls.
- Original files are never overwritten (the SDK refuses; the CLI requires an
  explicit different `-o`).
- Reports and public API responses mask values.
- Temp files live in standard OS temp directories and are cleaned by the
  API/UI; the library never writes copies except the output you request.
- File size and page limits, format validation and safe error handling.
- Encrypted, opt-in pseudonymization vault (separate from irreversible redaction).

See [SECURITY.md](SECURITY.md) and [docs/security-model.md](docs/security-model.md).

## Architecture

```text
src/maskmydocs/
├── core/            scanner, redactor, verifier, MaskMyDocs facade
├── detectors/       base, regex, heuristics, contextual, custom, india/, ner, presidio
├── processors/      pdf, image, docx, text, spreadsheet, ocr
├── privacy/         metadata, hidden_content, policies, audit, barcode
├── pseudonymization/ engine + encrypted vault
├── models/          pydantic/dataclass models
├── cli/ api/ ui/    interfaces
└── plugins/         entry-point + file-based detector loading
```

Each layer is independently importable and testable. See
[docs/architecture.md](docs/architecture.md).

## Development

```bash
git clone <your fork>
cd MaskMyDocs
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e ".[dev,api,ui]"
python -m pytest -q
python -m ruff check src tests
python scripts/generate_sample_documents.py        # synthetic demo files
python benchmarks/benchmark.py --iterations 3
```

The test suite covers validators, detection, redaction across every supported
format, verification failures, CLI, REST API, security properties and detection
regressions. OCR paths are tested with a deterministic fake engine; the real
Tesseract binary is an environment prerequisite, not a CI dependency.

## Roadmap

Phase 1–5 capabilities are implemented in this repository. Next: multilingual
OCR validation, document classification, PPTX/ZIP support, webhook delivery,
GitHub Action hardening, and a 1.0 stability/API-freeze pass. See
[ROADMAP.md](ROADMAP.md) and [CHANGELOG.md](CHANGELOG.md).

## Contributing

Contributions are welcome — detectors, validators, processors, docs and
benchmarks. Please read [CONTRIBUTING.md](CONTRIBUTING.md) and
[CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md). Never include real personal data in
issues, fixtures or pull requests.

## License

MIT — see [LICENSE](LICENSE).

MaskMyDocs is not affiliated with Microsoft Presidio, PyMuPDF, Tesseract or any
identity authority. It does not claim to be the first PII or redaction project;
its value is the combination of offline document handling, Indian detection
packs, human review, verification and developer tooling.
