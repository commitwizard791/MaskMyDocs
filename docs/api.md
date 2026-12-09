# REST API

A thin FastAPI wrapper around the SDK, intended for **local or self-hosted**
use. It stores uploads in a temporary directory, never logs document contents,
and deletes artifacts after download or TTL expiry.

## Run

```bash
pip install "maskmydocs[api]"
uvicorn maskmydocs.api.app:app --host 127.0.0.1 --port 8000
```

Interactive schema: <http://127.0.0.1:8000/docs>.

`create_app()` is a factory, so you can inject a configured engine (dark launch,
tests, custom rules):

```python
from fastapi.testclient import TestClient
from maskmydocs.api.app import create_app
from maskmydocs.core.pipeline import MaskMyDocs

client = TestClient(create_app(engine=MaskMyDocs(rule_files=["rules/"])))
client.get("/health").json()
```

## Configuration

All settings come from the environment (`Settings.from_env()`):

| Variable | Default | Purpose |
|---|---|---|
| `MASKMYDOCS_API_KEY` | unset | When set, every mutating/data endpoint requires `X-API-Key` |
| `MASKMYDOCS_HOST` / `MASKMYDOCS_PORT` | `127.0.0.1` / `8000` | Defaults for your own launch command |
| `MASKMYDOCS_MAX_FILE_MB` | `100` | Upload size limit enforced by processors |
| `MASKMYDOCS_MAX_PAGES` | `500` | Page limit for multi-page formats |
| `MASKMYDOCS_OCR` | `false` | Enable OCR globally |
| `MASKMYDOCS_OCR_LANGUAGES` | `eng` | Comma-separated Tesseract language codes |
| `MASKMYDOCS_DPI` | `200` | Render DPI for OCR and rasterisation |
| `MASKMYDOCS_MIN_CONFIDENCE` | `review` | `review`/`low`/`medium`/`high` |
| `MASKMYDOCS_ENABLE_NER` | `false` | spaCy NER (requires the extra + model) |
| `MASKMYDOCS_ENABLE_PRESIDIO` | `false` | Presidio recognizers (requires the extra) |
| `MASKMYDOCS_LOCAL_ONLY` | `true` | Recorded in `/health`; no network calls exist in the core |

**Leaving `MASKMYDOCS_API_KEY` unset means the API is unauthenticated.** Bind to
loopback, or set a key — never expose an unauthenticated instance to a network
you do not control.

## Endpoints

### `GET /health`

No authentication. Reports readiness, version, available OCR engines, supported
formats and the `local_only` flag.

```json
{
  "status": "ok",
  "version": "0.9.0",
  "ocr_engines": ["none"],
  "formats": [".csv", ".docx", ".jpeg", ".jpg", ".pdf", ".png", ".tif", ".tiff", ".txt", ".xlsx", ".xlsm"],
  "local_only": true
}
```

`ocr_engines: ["none"]` is the honest answer when Tesseract is absent — scans
will produce no text, not a fake success.

### `POST /api/v1/scan`

`multipart/form-data`: `file` (required), `entities` (comma-separated names or
groups), `ocr` (bool).

Returns the public scan summary: document facts, `scan_status`, `text_source`,
`privacy` assessment, `counts_by_type`, `review_required`, `metadata`,
`hidden_content`, `warnings`, and `detections` with `masked_value` only. The
upload is deleted immediately.

```bash
curl -s -F "file=@invoice.pdf" -F "entities=contact,india" \
     http://127.0.0.1:8000/api/v1/scan | jq
```

### `POST /api/v1/redact`

`multipart/form-data`: `file`, `entities`, `style` (`black_box` default),
`policy`, `verify` (default true), `include_passport` (default true).

Returns the redaction summary plus `download_token` and `download_url`. The
sanitized file is retained for 10 minutes or until downloaded once.

```bash
curl -s -F "file=@invoice.pdf" -F "policy=invoice_sharing" \
     http://127.0.0.1:8000/api/v1/redact | jq '.entities_redacted, .download_url'
```

### `GET /api/v1/download/{token}`

Single-use download. Returns `404` for unknown, expired or already-used tokens,
and sets `Cache-Control: no-store`. The token is consumed *before* the response
streams, so a retry needs a fresh redaction.

### `POST /api/v1/verify`

`multipart/form-data`: `file` (the export), optional `source` (the original),
optional `entities`. With `source`, residual-value checking is enabled; without
it the report is `incomplete` by design.

### `POST /api/v1/report`

`multipart/form-data`: `file`, `entities`. Returns a pre-redaction Privacy
Passport (counts and warnings, no values), useful for triage before committing to
a policy.

### `GET /api/v1/policies` and `GET /api/v1/formats`

Read-only catalogues; no authentication, no document data.

### `POST /api/v1/rules/validate`

Upload a YAML/JSON rule file; returns the rule count and names, or `400` with the
validation error. Useful in CI to fail a build on a broken detector pack.

## Responses and privacy

- Detection objects serialise through `Detection.public_dict()`, which emits
  `masked_value` (e.g. `r***@***.com`) and never the original.
- Error responses carry exception messages, not document content. Attempting to
  verify a corrupt file returns a message naming the file, not its bytes.
- The API does not enable CORS. Add middleware deliberately if you need a
  browser client on another origin.
- `GET` catalogues and `/health` are unauthenticated by design; everything that
  accepts a document requires the key when one is configured.

## Operational notes

- Uploads are streamed to a per-request directory (`maskmydocs_api_*` under the
  OS temp dir) with a 1 MiB copy buffer, then removed.
- The workspace directory is deleted on shutdown; expired jobs are swept on the
  next mutating request.
- The service is synchronous. Run multiple workers behind a reverse proxy if you
  need concurrency, and keep each worker's workspace on local disk.
- For containerised use, see the `Dockerfile` and `docker-compose.yml`; they bind
  to `0.0.0.0` inside the container, so set `MASKMYDOCS_API_KEY` before
  publishing the port.
