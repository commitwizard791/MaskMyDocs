# REST API examples

Start the service (see [docs/api.md](../docs/api.md)):

```bash
pip install "maskmydocs[api]"
export MASKMYDOCS_API_KEY="$(python -c 'import secrets; print(secrets.token_urlsafe(32))')"
uvicorn maskmydocs.api.app:app --host 127.0.0.1 --port 8000
```

```bash
export API=http://127.0.0.1:8000
export KEY="$MASKMYDOCS_API_KEY"
```

Generate a synthetic document to play with:

```bash
python scripts/generate_sample_documents.py
mv examples/sample_documents/sample_invoice.pdf /tmp/invoice.pdf
```

## Health and catalogues

```bash
curl -s "$API/health" | jq
# { "status": "ok", "ocr_engines": ["none"], "formats": [...], "local_only": true }

curl -s "$API/api/v1/policies" | jq '.policies[].name'
curl -s "$API/api/v1/formats" | jq
```

`ocr_engines: ["none"]` means Tesseract is not installed: scanned documents will
have no text layer and therefore no detections.

## Scan

```bash
curl -s -H "X-API-Key: $KEY" \
     -F "file=@/tmp/invoice.pdf" \
     -F "entities=contact,india" \
     "$API/api/v1/scan" | jq '{found: (.detections|length), counts_by_type, readiness: .privacy.readiness}'
```

Inspect one detection — note that only a masked preview is returned:

```bash
curl -s -H "X-API-Key: $KEY" -F "file=@/tmp/invoice.pdf" "$API/api/v1/scan" \
  | jq '.detections[0] | {entity_type, masked_value, page, confidence, method, rule, suggested_action}'
```

## Redact and download

```bash
RESPONSE=$(curl -s -H "X-API-Key: $KEY" \
  -F "file=@/tmp/invoice.pdf" \
  -F "policy=invoice_sharing" \
  "$API/api/v1/redact")

echo "$RESPONSE" | jq '{entities_redacted, verification: .verification.status, url: .download_url}'

URL=$(echo "$RESPONSE" | jq -r '.download_url')
curl -s -H "X-API-Key: $KEY" -o /tmp/invoice_clean.pdf "$API$URL"
```

The download token is single-use and expires after 10 minutes; downloading twice
returns `404`.

## Verify an export against its source

```bash
curl -s -H "X-API-Key: $KEY" \
  -F "file=@/tmp/invoice_clean.pdf" \
  -F "source=@/tmp/invoice.pdf" \
  "$API/api/v1/verify" | jq '{status, residual_entities, manual_review_required}'
```

Without `source`, residual checking is impossible and the status is
`incomplete` — that is intentional, not a bug.

## Pre-redaction report

```bash
curl -s -H "X-API-Key: $KEY" -F "file=@/tmp/invoice.pdf" \
  "$API/api/v1/report" | jq '{entities_detected, verification_status, warnings}'
```

## Validate a custom rule pack in CI

```bash
cat > /tmp/rules.yaml <<'YAML'
rules:
  - name: employee_id
    entity: EMPLOYEE_ID
    pattern: '\bEMP-\d{6}\b'
    confidence: high
YAML

curl -s -H "X-API-Key: $KEY" -F "file=@/tmp/rules.yaml" \
  "$API/api/v1/rules/validate" | jq
# { "rules": 1, "names": ["employee_id"] }
```

## Error handling

```bash
# Unsupported format -> 400 with a message, never file contents
curl -s -o /dev/null -w '%{http_code}\n' -H "X-API-Key: $KEY" \
  -F "file=@README.md" "$API/api/v1/scan"     # 400: unsupported format

# Missing/invalid key when one is configured -> 401
curl -s -o /dev/null -w '%{http_code}\n' -F "file=@/tmp/invoice.pdf" "$API/api/v1/scan"
```

## JavaScript / TypeScript

`fetch` + `FormData` are enough; see [js/scan.mjs](js/scan.mjs) for a complete
script. The typed shape of a scan response is:

```ts
type Detection = {
  id: string;
  entity_type: string;
  masked_value: string;      // never the original value
  page: number;
  confidence: "high" | "medium" | "low" | "review";
  method: string;
  rule: string;
  review_required: boolean;
  bbox: [number, number, number, number] | null;
  label: string | null;
  suggested_action: "redact" | "review";
};
```
