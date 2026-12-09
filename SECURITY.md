# Security Policy

MaskMyDocs handles confidential documents. Security bugs are treated as product
bugs, not backlog items.

## Supported versions

| Version | Supported |
|---|---|
| 0.9.x (current) | ✅ security fixes |
| < 0.9 | ❌ |

The project is pre-1.0; APIs may change between minor releases.

## Reporting a vulnerability

Please **do not open a public issue** for security problems.

- Use GitHub's private vulnerability reporting ("Security" → "Report a
  vulnerability") on the repository.
- If unavailable, contact the maintainers listed in the repository profile.
- Include: affected version, platform, a minimal reproduction using **synthetic**
  data, and the impact you observed.

We aim to acknowledge within 72 hours, agree a disclosure timeline, and credit
reporters who want credit. Never send real Aadhaar/PAN/passport numbers, real
customer documents or credentials.

## Security properties this project aims to provide

1. **Local processing** — no document content is sent anywhere by the library,
   CLI, API or UI. Plugins are explicit, in-process extensions; only install
   plugins you trust.
2. **Real removal** — PDF text under redaction rectangles is deleted from the
   content stream; image-only PDF pages are rasterised so covered pixels are
   destroyed; images are re-encoded without EXIF.
3. **Original protection** — output paths are validated; the SDK refuses to
   overwrite the source file.
4. **Safe reporting** — scan results, risk reports, batch summaries and Privacy
   Passports mask values. Passports contain counts and statuses only.
5. **Metadata and hidden content** — PDF metadata/XMP/attachments/forms,
   DOCX core/app properties/comments, XLSX workbook properties/hidden sheets and
   image EXIF are inspected and sanitized.
6. **Bounded input** — size/page limits, format validation and clear errors for
   malformed or unsupported files.

## Known limitations (by design, documented)

- Detection is pattern/heuristic/NLP-based and **can miss** sensitive content,
  especially in images, unusual layouts, handwriting, and non-Latin scripts not
  yet validated.
- Verification is text/structure based. It cannot prove that a rendered page
  looks sanitized. OCR-based verification is approximate.
- `blur` and `pixelate` are visual obfuscation, not guaranteed removal. Use
  `black_box` for sensitive identifiers.
- DOCX comments and app properties are stripped, but arbitrary OOXML extensions
  and tracked changes inside embedded objects may not be fully understood.
- PDF JavaScript is detected and reported; it is not executed.
- Password-protected PDFs are rejected.
- Pseudonymization is consistent within a `MaskMyDocs` instance. Cross-run
  consistency requires exporting/loading the encrypted vault.
- The optional local NLP (spaCy/Presidio) and OCR backends are third-party code;
  review their security posture separately.

No automated tool can guarantee that a document is safe to publish. Review the
output before sharing it.

## Hardening checklist for deployments

- Bind the API/UI to `127.0.0.1` unless you put it behind an authenticated proxy.
- Set `MASKMYDOCS_API_KEY` when the API is reachable by others.
- Run the container as the non-root user (the provided Dockerfile does).
- Keep the temp volume on an encrypted disk if documents are highly sensitive.
- Pin dependencies and rebuild images regularly.
- Do not enable plugins or remote rule files from untrusted sources.
