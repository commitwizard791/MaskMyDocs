# MaskMyDocs API container (local-first; no external services are contacted).
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

# Tesseract provides local OCR. No language data leaves the container.
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        tesseract-ocr \
        tesseract-ocr-eng \
        libgl1 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY pyproject.toml README.md LICENSE ./
COPY src ./src
RUN pip install ".[api,ui]"

RUN useradd --create-home --uid 10001 maskmydocs \
    && mkdir -p /data \
    && chown -R maskmydocs:maskmydocs /app /data
USER maskmydocs

EXPOSE 8000 8501

CMD ["uvicorn", "maskmydocs.api.app:app", "--host", "0.0.0.0", "--port", "8000"]
