# Security Model

This page states what MaskMyDocs protects, how, and what it explicitly does not
protect. It is written to be audited, not to reassure.

## Threat model

**Assets.** The contents of the documents being processed, the identity of the
people named in them, and the location/workflow information in their metadata.

**Adversaries considered.**

1. A recipient of the sanitized document (or anyone who obtains it later) who
   extracts text, metadata, embedded objects and previous revisions.
2. A network observer or a third-party service, if the tool is misconfigured to
   send data somewhere.
3. An operator reading logs, crash reports or temp directories on the machine.
4. Accidental self-exposure: overwriting the original, leaving a temp copy, or
   sharing the report instead of the document.

**Out of scope.** A compromised host, a malicious plugin, memory scraping by a
process with the same privileges, forensic recovery from disks/backups/swap, and
copies of the document that were shared before MaskMyDocs ran.

## Controls

### Local processing

The core package imports no HTTP client and makes no network calls. There is no
telemetry, no update check and no cloud fallback. Plugins and the optional
NER/Presidio backends run in-process with local models. `MASKMYDOCS_LOCAL_ONLY`
defaults to true and is surfaced by `/health`; nothing in the codebase changes
behaviour when it is false.

The one network-capable component is a plugin *you* install — see "Plugins"
below.

### Originals are never modified

`MaskMyDocs.redact()` refuses when source and destination resolve to the same
path, unless `allow_original_overwrite=True` is passed explicitly. The CLI
derives `name_redacted.ext` when `-o` is omitted, and `redact_regions()` has no
override at all. Batch writes into a separate `maskmydocs_output/` directory.

### No sensitive values in output

`Detection.value` is excluded from serialisation paths:

- `Detection.public_dict()` emits `masked_value` only.
- `ScanResult.to_public_dict()`, `RedactionResult.to_public_dict()` and
  `RiskReport.to_public_dict()` use those public dictionaries.
- Passports, Markdown reports and risk reports are built from counts and check
  statuses; they never receive a raw value.
- Metadata previews go through `mask_preview()`.

Error messages name the file and the failure, never the content. Detector
failures are reported as `Detector <name> failed: <exception>`, which cannot
include the matched span.

### Temporary files

The library writes exactly one file: the output you asked for. The API stages
uploads in a per-request directory under the OS temp dir, removes each upload
after scanning, and deletes the artifact on download or after a 10-minute TTL;
the whole workspace is removed on shutdown. The Streamlit UI uses the same
pattern. Nothing is written to the current working directory implicitly.

### Metadata and hidden content

See [redaction-and-verification.md](redaction-and-verification.md) for the field
list. In short: authors, creators, company/manager fields, XMP, EXIF/GPS,
PDF attachments/JavaScript/annotations, DOCX comments/custom XML/embeddings and
workbook properties are removed or neutralised, and timestamps are normalised.
Anything that could not be handled is reported as a warning and reflected in the
verification status.

### Input validation and limits

- Unknown extensions are rejected (`DocumentError`), not passed to a generic
  parser.
- `max_file_size_mb` (100) and `max_pages` (500) are enforced by every processor.
- Parsing is delegated to PyMuPDF, Pillow, python-docx and openpyxl. A malformed
  file raises a `MaskMyDocsError` subclass; partial state is not written.
- Archive-format handling (DOCX/XLSX) rewrites parts explicitly rather than
  unpacking to disk, so zip traversal is not reachable.

### Verification before you share

Export verification is on by default, and its failure modes are conservative:
unknown → `incomplete`, uncheckable → `manual_review`/`unsupported`, never a
silent `passed`. `--fail-on-review` turns "a human must look at this" into a
non-zero exit code for CI.

### API deployment

- `X-API-Key` is enforced on every endpoint that accepts or returns documents
  when `MASKMYDOCS_API_KEY` is set. Comparison is a plain string equality —
  adequate for a loopback service, not hardened against timing analysis.
- Download tokens are 128-bit UUID4 hex, single-use, and expire after 600 s.
- No CORS is enabled, so a browser on another origin cannot read responses by
  default.
- Uploads are saved under a random per-request directory; the filename is
  reduced to its basename and dot-files are renamed, so path traversal through
  `filename` is not possible.

## Residual risks

| Risk | Reality |
|---|---|
| Missed entity | The dominant risk. Detection is pattern- and heuristic-based; a novel format or a name in an Indic script can be missed. Review the output. |
| Pixel-level remnants | Text-layer removal is verified, pixels are not. Render and look at the page for high-stakes documents. |
| Blur/pixelation | Recoverable in principle. Not equivalent to removal. |
| OCR errors | Text that OCR misread is neither detected nor redacted. Quality warnings exist, but a human must judge scans. |
| Other copies | MaskMyDocs cannot recall files already shared, nor clean backups, sync history or the original's filesystem slack. |
| Malicious documents | Parser vulnerabilities are inherited from the underlying libraries. Keep dependencies patched; do not process untrusted files with elevated privileges. |
| Malicious plugins | Plugins execute in-process with full access to the document and the filesystem. Install only code you trust. |
| Unauthenticated API | If `MASKMYDOCS_API_KEY` is unset, anyone who can reach the port can submit documents. Bind to loopback. |

## Pseudonymization vault

`Pseudonymizer` keeps a per-instance map so `PERSON_001` is stable across files.
That mapping exists only in memory and is discarded with the engine.

`pseudonymization/vault.py` provides an **opt-in** encrypted mapping file
(`pip install "maskmydocs[vault]"`, `cryptography`) for reversible
pseudonymization. It is not part of the default workflow: irreversible redaction
does not create a mapping, and nothing in the pipeline writes a vault unless you
construct one and pass it in. Treat a vault key like the document itself — it
reverses the protection.

## Reporting a vulnerability

See [SECURITY.md](../SECURITY.md). Please include the version, a synthetic
reproduction, and whether the issue is a detection gap, a redaction failure, a
verification false-positive, or a data-handling issue. Never attach a real
document.
