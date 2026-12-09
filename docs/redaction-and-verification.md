# Redaction and Verification

Redaction must *remove* content, not hide it. This page describes exactly what
each processor does, what the verifier can prove, and where a human still has to
look.

## Styles

Selected with `style=` (SDK), `--style` (CLI) or `style` (API).

| Style | PDF | Image | DOCX / TXT / CSV / XLSX |
|---|---|---|---|
| `black_box` (default) | Text removed from the content stream, black rectangle drawn | Opaque black fill | `[REDACTED]` |
| `remove` | Text removed, white fill | Opaque white fill | Empty string |
| `partial_mask` | Text removed, `XXXXXXX210`-style replacement inserted | Same text label drawn in the box | `XXXXXXX210` (separators and last 3 kept) |
| `label` | Text removed, `[EMAIL REDACTED]` inserted | Same text label drawn in the box | `[EMAIL REDACTED]` |
| `pseudonym` | Text removed, `PERSON_001` inserted | Same text label drawn in the box | `PERSON_001`, consistent per engine instance |
| `blur` | Unsupported → falls back to `black_box` with a warning | Gaussian blur over the region | Falls back to `[REDACTED]` |
| `pixelate` | Unsupported → falls back to `black_box` with a warning | Mosaic blocks over the region | Falls back to `[REDACTED]` |

`blur` and `pixelate` are **visual obfuscation only**. Aggressive deblurring and
partial recovery are real attacks against small text, so they are not treated as
equivalent to removal and are never the default.

## What each processor actually does

### PDF (`processors/pdf.py`)

1. Every selected span is located on its page, from the detection's bounding box
   or by searching the page for the value within the expected region.
2. `page.add_redact_annot(rect, ...)` marks the area, then `page.apply_redactions()`
   **rewrites the page content stream**: the glyphs are gone, the text no longer
   exists in the PDF, and `strings output.pdf | grep value` finds nothing.
3. Replacement text for `label`/`partial_mask`/`pseudonym` is inserted with
   `page.insert_text()`. Because it is inserted after the stream rewrite, it may
   appear at the end of the page's extraction order even though it is drawn at
   the original position. Visual placement is preserved; text order is not.
4. Document metadata, XMP, embedded files, annotations and JavaScript are
   removed or neutralised, and timestamps are normalised to `2000-01-01`.
5. Incremental updates are not preserved: the file is written fresh, so deleted
   content is not recoverable from an appended revision.

**Scanned PDFs (no text layer).** When OCR produced the text, redaction cannot
operate on glyphs that do not exist. The processor draws the redactions on the
rendered page and **replaces the page with a rasterised image**, so the original
pixels and any hidden text layer are destroyed. The consequence is explicit: the
output page has no text layer, so the verifier reports `manual_review` and asks
for a visual check.

### Images (`processors/image.py`)

Regions are found by OCR coordinates (or by caller-supplied rectangles), then
filled with an opaque colour, blurred or pixelated on the actual pixel buffer.
The output is re-encoded without EXIF, GPS, XMP or comments. For `black_box`,
`remove`, `blur` and `pixelate`, the underlying pixels are overwritten — a
lossless re-save cannot bring the original text back. Text-label styles draw
replacement text over the filled box.

### DOCX (`processors/docx.py`)

Text is replaced inside the existing runs, so formatting, tables, headers and
footers survive while the original characters do not. If a value spans several
runs, the runs are rebuilt and the surrounding formatting is reapplied. The
package is then sanitised: `docProps/core.xml` is rewritten with neutral values,
`docProps/app.xml` is reduced, comments, custom XML, embeddings and tracked
change records are removed, and the relationship/content-type entries are
updated so the document still opens.

### TXT / Markdown / LOG and CSV / TSV / XLSX

Text-like formats are rewritten value-by-value from the end of the line/cell
backwards, so offsets stay valid. Spreadsheets are rewritten cell by cell;
hidden sheets, cell comments and workbook properties are inspected and reported,
and workbook metadata is cleared.

## What happens to metadata

| Field class | Action |
|---|---|
| Author, last-modified-by, company, manager, comments | Cleared |
| Creator/producer, title, subject, keywords, category | Cleared |
| Creation/modification timestamps | Normalised to `2000-01-01T00:00:00` |
| XMP packets, EXIF (incl. GPS), image comments | Removed |
| PDF attachments, embedded files, JavaScript, annotations | Removed |
| DOCX comments, custom XML, embeddings, tracked changes | Removed |
| XLSX hidden sheets, comments | Reported; comments removed |

Anything the processor cannot remove is reported in `warnings` and appears in the
verification `metadata` / `hidden_content` checks — it is not quietly ignored.

## Verification

Verification re-opens the **output** as an untrusted file and re-extracts
everything. Checks are:

| Check | Fails when |
|---|---|
| `output_readable` | The output cannot be parsed (also raises `VerificationError`) |
| `residual_values` | Any redacted value is still findable in the output text |
| `metadata` | Medium- or high-risk metadata fields remain |
| `hidden_content` | A high-risk structure remains (warnings → `manual_review`) |
| `page_structure` | Page count changed versus the source |
| `text_layer` | No extractable text remains (→ `manual_review`, not `passed`) |

`residual_values` compares the re-extracted text against the values that were
selected for redaction. It normalises whitespace and case, and falls back to a
digit-only comparison for long numeric identifiers, so `2345 6789 0123` is
matched against `234567890123`. Values shorter than four characters are not
compared, because a 2–3 character match would be meaningless.

Aggregation is worst-case: one `failed` check makes the whole report `failed`,
and `manual_review` outranks `unsupported`, which outranks `incomplete`, which
outranks `passed`.

### Status meanings

| Status | Meaning |
|---|---|
| `passed` | Every applicable check passed and no redacted value survived |
| `failed` | A value survived, risky metadata remained, or a high-risk structure was found |
| `manual_review` | Automated checks passed but a visual/approximate check is required |
| `incomplete` | Verification could not be completed (e.g. no `--source`) |
| `unsupported` | The format cannot be checked automatically (image without OCR) |

### What verification does not prove

- It does **not** prove that every sensitive value was detected. It checks that
  the values it was given are gone.
- It does **not** inspect pixels. A `black_box` PDF is verified by text, not by
  rendering; a visual check is still the gold standard.
- It does **not** guarantee that no other tool can recover data from the file
  system, backups or previously shared copies.

## Reproducing a verification

```bash
maskmydocs redact invoice.pdf -o invoice_clean.pdf --passport passport.json --report report.md
maskmydocs verify invoice_clean.pdf --source invoice.pdf
maskmydocs verify invoice_clean.pdf --source invoice.pdf --json
```

Exit codes: `0` passed/manual-review-without-flag, `1` failed, `2` usage or
processing error, `3` manual review required (`--fail-on-review`).

```python
result = MaskMyDocs().redact("invoice.pdf", "clean.pdf")
print(result.verification.status)          # "passed"
print(result.verification.residual_entities)
for check in result.verification.checks:
    print(check.name, check.status, check.detail)

result.verification.check("residual_values").status
```

## Manual regions

When detection misses something, redact by coordinates instead:

```python
from maskmydocs import MaskMyDocs, RedactionRegion

MaskMyDocs().redact_regions(
    "scan.png",
    "scan_clean.png",
    [RedactionRegion(page=1, bbox=(120, 340, 420, 372))],
)
```

`page` is 1-based; `bbox` is `(x0, y0, x1, y1)` in PDF points for PDFs and pixels
for images. Region redaction cannot produce residual-value checks (there is no
value to compare), so it reports `manual_review` by default.

## Privacy Passport and score

```json
{
  "document": "invoice_clean.pdf",
  "scan_status": "completed",
  "entities_detected": 11,
  "entities_redacted": 11,
  "metadata_inspected": true,
  "metadata_sanitized": true,
  "hidden_content_inspected": true,
  "verification_status": "passed",
  "manual_review_required": false,
  "privacy_score": 100,
  "disclaimer": "Automated detection and verification reduce but cannot eliminate..."
}
```

The passport contains counts, check outcomes and a disclaimer. It never contains
source values, masked previews of them, or file paths beyond the file name.

`privacy_score` is `round(100 * passed_checks / applicable_checks)` over the
verification checks. It measures **sanitisation checks only**; a document that
scored 100 can still contain an entity the detectors never saw. The methodology
string travels with the score in every report for exactly this reason.
