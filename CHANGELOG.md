# Changelog

All notable changes are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
semantic versioning with pre-1.0 caveats.

## [Unreleased]

### Added

- OCR finds the Tesseract program automatically in its standard install
  folders (e.g. `C:\Program Files\Tesseract-OCR` on Windows, Homebrew on
  macOS), so it no longer has to be on `PATH`. Set `MASKMYDOCS_TESSERACT` to
  the executable's full path for unusual locations.
- `maskmydocs --version` option.

### Changed

- OCR error messages and the UI warning explain how to install Tesseract.
- The Streamlit UI shows a warning and disables folder batch processing when it
  runs as a hosted demo (e.g. Streamlit Community Cloud).

## [0.9.0] — 2026-11-18

First beta of the complete document privacy toolkit. Everything listed is
implemented and covered by the test suite unless marked otherwise.

### Added

- **Formats**: PDF (digital + scanned), PNG, JPEG, TIFF, BMP, WebP, DOCX,
  TXT/Markdown/LOG, CSV/TSV, XLSX/XLSM.
- **Detection**: general PII recognizers (email, phone, cards with Luhn, IP,
  URL, username, SSN, IBAN, DOB, names, addresses, organizations, OTP),
  India pack (Aadhaar/Verhoeff, PAN, GSTIN checksum, IFSC, UPI, mobile, voter ID,
  passport, driving licence, vehicle registration, PIN code, bank account),
  context-aware confidence adjustment and overlap deduplication.
- **Extensibility**: YAML/JSON custom rules, Python plugin loading (entry points
  and files), optional Presidio and spaCy adapters.
- **Redaction**: true PDF text removal, scanned-page rasterisation, image
  black-box/blur/pixelate, DOCX run-preserving replacement, CSV/XLSX/TXT cell
  replacement, manual redaction regions.
- **Privacy**: metadata inspection and sanitization, hidden-content inspection
  (PDF annotations/attachments/forms/layers/JS, DOCX comments/app properties/
  tracked changes, XLSX hidden sheets/comments, image EXIF), privacy assessment,
  Privacy Passport JSON, Markdown reports, risk inspector, optional QR decoding.
- **Identity**: consistent pseudonymization, format-preserving masking,
  encrypted opt-in pseudonymization vault.
- **Verification**: post-export re-reading, residual value detection, metadata
  and hidden-content checks, page-count checks, explicit
  passed/failed/incomplete/manual_review/unsupported statuses.
- **Interfaces**: Typer CLI, FastAPI service with single-use download tokens and
  optional API key, Streamlit review UI, Python SDK facade.
- **Ops**: Dockerfile with local Tesseract, docker-compose (API + UI), CI
  workflow, GitHub Privacy Guard composite action and example workflow.
- **Quality**: 98 tests across validators, detection, processors, CLI, API,
  security properties and regression fixtures; Ruff configuration; benchmark and
  synthetic-sample scripts.

### Known limitations

- OCR requires an external Tesseract binary; OCR paths are tested with a fake
  engine in CI.
- spaCy/Presidio extras are adapters and are not installed in the default test
  environment.
- PPTX, ZIP archives, document classification/matching, webhooks and enterprise
  features are not implemented yet.
- Verification is text/structure based, not a visual guarantee.

## Earlier milestones

The 0.1–0.8 capabilities (core engine, India pack, OCR, UI, SDK/CLI, metadata,
passport/policies, plugins/API) were folded into this first public beta rather
than published as separate releases.
