# Roadmap

MaskMyDocs is built in layers. The current beta implements Phases 1–5 and large
parts of Phase 6. This file states what exists, what is next, and what is
explicitly not done yet. No dates are promised.

## Status vs. original plan

| Phase | Scope | Status |
|---|---|---|
| 1 Foundation | package layout, PDF/image extraction, basic detection | ✅ done |
| 2 Intelligent detection | Presidio-style recognizers, India pack, context, confidence, OCR | ✅ done (Presidio/spaCy adapters optional) |
| 3 Secure redaction | PDF/image redaction, metadata, hidden content, verification | ✅ done |
| 4 User experience | dashboard, upload, previews, review, export | ✅ Streamlit review UI |
| 5 Developer ecosystem | SDK, CLI, API, JSON, Docker, custom detectors | ✅ done |
| 6 Advanced intelligence | multilingual OCR, classification, QR, pseudonymization, reports | 🔶 partial (see below) |
| 7 Community launch | docs, samples, actions, contribution guides, 1.0 | 🔶 in progress |

## Release plan

| Release | Focus | State |
|---|---|---|
| 0.1 | Basic PDF/image extraction and PII detection | folded into 0.9 beta |
| 0.2 | Indian PII recognition and redaction | folded into 0.9 beta |
| 0.3 | OCR and verification | folded into 0.9 beta |
| 0.4 | UI and batch processing | folded into 0.9 beta |
| 0.5 | CLI and Python SDK | folded into 0.9 beta |
| 0.6 | Metadata and hidden-content inspection | folded into 0.9 beta |
| 0.9 | Privacy Passport, policies, plugins, API, hardening | **current** |
| 1.0 | Stable API, multilingual validation, packaging polish | planned |

## Next (priority order)

1. **1.0 hardening** — freeze the public Python API, add deprecation policy,
   expand fixtures, publish reproducible benchmarks with documented hardware.
2. **Multilingual OCR validation** — Hindi, Marathi, Gujarati, Bengali, Tamil,
   Telugu, Kannada, Malayalam and Punjabi, each validated against representative
   samples before being advertised.
3. **Document classification** — resume/invoice/identity/statement/legal/medical
   classifiers that select policies automatically.
4. **PPTX and ZIP batches** — real parsing and sanitization, not extension
   acceptance.
5. **Verification depth** — visual diffing, image-pixel sampling, structured PDF
   object audits.
6. **GitHub Privacy Guard** — packaged action with SARIF output and policy files,
   tested in this repository's own workflows.
7. **Webhook delivery** — signed callbacks for API jobs, opt-in only.
8. **Community detector packs** — a documented pack format and index.

## Explicitly out of scope for now

- Cloud processing or hosted storage of user documents.
- Uploading documents to third-party AI APIs.
- Claiming detection completeness or calibrated probability scores.
- Enterprise RBAC, multi-tenant workspaces, quotas and audit management until the
  single-user product and engine are proven.
- Legal compliance certifications (the project provides tooling, not legal advice).

## How to influence the roadmap

Open a discussion or a feature request that states the user problem, the document
types involved, and how success would be verified. Security and false-negative
fixes outrank new formats.
