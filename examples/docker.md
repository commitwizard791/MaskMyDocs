# Docker examples

The image ships the API (and the UI extra), runs as a non-root user and installs
Tesseract with English language data. No document content leaves the container.

## Build

```bash
docker build -t maskmydocs:0.9.0 .
```

The build copies `pyproject.toml`, `README.md`, `LICENSE` and `src/`. Keep those
paths intact if you adapt the Dockerfile.

## API

```bash
docker run --rm -p 127.0.0.1:8000:8000 \
  -e MASKMYDOCS_API_KEY=change-me \
  maskmydocs:0.9.0
```

Binding to `127.0.0.1` keeps the service off your network. The container listens
on `0.0.0.0` internally (that is the CMD), so never publish the port without a
key.

```bash
curl -s -F "file=@examples/sample_documents/sample_invoice.pdf" \
  http://127.0.0.1:8000/api/v1/scan | jq '.detections | length'
```

## Compose (API + UI)

`docker-compose.yml` starts both services with a shared, ephemeral temp volume:

```bash
export MASKMYDOCS_API_KEY="$(python -c 'import secrets; print(secrets.token_urlsafe(32))')"
docker compose up --build
# API: http://127.0.0.1:8000/docs
# UI : http://127.0.0.1:8501
```

## Batch processing from the command line

Mount the input read-only and write to a separate output directory, so the
originals cannot be modified by the container:

```bash
mkdir -p out
docker run --rm \
  -v "$PWD/inbox:/data/in:ro" \
  -v "$PWD/out:/data/out" \
  maskmydocs:0.9.0 \
  maskmydocs batch /data/in --output-dir /data/out --policy strict --json
```

Because the API is the image's default command, override it as shown above. To
scan a single mounted file:

```bash
docker run --rm -v "$PWD:/work" maskmydocs:0.9.0 \
  maskmydocs inspect /work/invoice.pdf --fail-on high
```

## OCR languages

The default image installs only `tesseract-ocr-eng`. For Hindi, Marathi or other
scripts, extend the image:

```dockerfile
FROM maskmydocs:0.9.0
USER root
RUN apt-get update \
    && apt-get install -y --no-install-recommends tesseract-ocr-hin tesseract-ocr-mar \
    && rm -rf /var/lib/apt/lists/*
USER maskmydocs
```

Then run with `-e MASKMYDOCS_OCR=true -e MASKMYDOCS_OCR_LANGUAGES=eng,hin`.

## Hardening notes

- Mount inputs read-only (`:ro`); redaction never needs write access to the source.
- Do not mount a host directory as the API workspace; the container manages its
  own temp directory and deletes it on shutdown.
- Set memory/CPU limits (`--memory 2g --cpus 2`) when processing untrusted files.
- The image runs as UID 10001; make sure mounted output directories are writable
  by that user (`-u "$(id -u):$(id -g)"` is a common alternative).
- Pin the base image digest for reproducible builds.
