# Benchmarks

The numbers below were produced by `benchmarks/benchmark.py` in this repository.
They are single-process, single-threaded timings on synthetic documents, and
they describe **this machine**, not a service-level guarantee.

## Environment

| Item | Value |
|---|---|
| Tool | MaskMyDocs 0.9.0 |
| Python | 3.13.12 |
| OS | Windows 11 (10.0.26340) |
| CPUs | 32 logical |
| PyMuPDF | 2.1 |
| OCR | disabled (Tesseract not installed) |
| Iterations | 3 timed runs per operation after one warm-up |

Raw output: [`results.json`](../benchmarks/results.json) (also written by `--json`).

## Method

For each synthetic document the harness runs the operation once to warm import
caches, font loading and regex compilation, then times it three times and
reports the median. `scan` and `redact` are measured separately; `redact`
includes full post-export verification. Documents are generated into a temporary
directory and contain checksum-valid but entirely invented identifiers.

```bash
python benchmarks/benchmark.py --iterations 3 --json benchmarks/results.json
```

## Results

| Case | Units | Candidates | Redacted | Scan (s, median) | Redact+verify (s, median) | Units/s | Verification |
|---|---|---|---|---|---|---|---|
| pdf_1_page | 1 page | 11 | 11 | 0.030 | 0.127 | 7.9 | passed |
| pdf_10_pages | 10 pages | 110 | 110 | 0.107 | 0.693 | 14.4 | passed |
| txt_40_blocks | 40 blocks | 480 | 480 | 0.230 | 1.866 | 21.4 | passed |
| csv_4_rows | 4 rows | 10 | 10 | 0.007 | 0.022 | 184.3 | passed |
| xlsx_3_rows | 3 rows | 7 | 7 | 0.041 | 0.127 | 23.6 | passed |
| docx_1_page | 1 page | 7 | 7 | 0.080 | 0.326 | 3.1 | passed |

Reading the table:

- **PDF scales roughly linearly** with pages here (0.107 s scan for 10 pages vs
  0.030 s for 1 page, which includes a fixed startup cost). The 10-page document
  holds 110 candidates, so per-candidate cost is small; per-page work dominates.
- **Text is the slowest per byte** because every line is a separate unit and 480
  values are detected and replaced. A single small text file is effectively
  instant.
- **DOCX has the highest fixed cost** (OPC package open, XML rewrite, part
  stripping) which is why 1 page takes 0.326 s while a 4-row CSV takes 0.022 s.
- **Verification is the expensive half of `redact`.** Redaction without
  verification is materially faster; it is on by default because an unverified
  redaction is not a result you should ship.

## What these numbers do not cover

- **OCR.** No OCR engine was installed for this run, so scanned documents,
  rasterisation and OCR verification are absent from the timings. Expect OCR to
  dominate runtime on scanned input by an order of magnitude or more.
- **Large files.** The benchmark's biggest PDF is 10 pages with 110 entities.
  The 500-page / 100 MB defaults exist to bound memory, not because those
  documents were profiled.
- **Memory.** Not measured. A 10-page PDF is small; peak RSS on large scans is
  still uncharacterised.
- **Concurrency.** The engine is not thread-safe; these are serial timings.
- **Multilingual OCR, NER and Presidio.** Optional backends are off.

## Reproducing and reporting

If you publish numbers, include the tool version, Python version, OS, PyMuPDF
version, CPU model, OCR availability, iteration count and the raw JSON. Synthetic
documents only — never benchmark on real personal data.

To compare against a change, run the same command before and after on the same
machine and quote the medians, not the minimums.
