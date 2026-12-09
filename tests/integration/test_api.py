"""REST API contract, download flow and API-key enforcement."""

from __future__ import annotations

import json

from fastapi.testclient import TestClient

from maskmydocs import MaskMyDocs
from maskmydocs.api import create_app
from maskmydocs.config import Settings


def client(engine: MaskMyDocs | None = None, settings: Settings | None = None) -> TestClient:
    return TestClient(create_app(engine or MaskMyDocs(), settings))


def test_health_and_formats():
    api = client()
    response = api.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"
    assert ".pdf" in api.get("/api/v1/formats").json()["formats"]


def test_scan_endpoint(sample_pdf, pii):
    api = client()
    with sample_pdf.open("rb") as handle:
        response = api.post(
            "/api/v1/scan",
            files={"file": ("invoice.pdf", handle, "application/pdf")},
        )
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["counts_by_type"]["EMAIL"] == 1
    assert pii["email"] not in response.text
    assert pii["pan"] not in response.text


def test_redact_download_and_verify(sample_pdf, pii):
    api = client()
    with sample_pdf.open("rb") as handle:
        response = api.post(
            "/api/v1/redact",
            files={"file": ("invoice.pdf", handle, "application/pdf")},
            data={"style": "black_box"},
        )
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["entities_redacted"] > 0
    assert pii["email"] not in response.text
    token = payload["download_token"]

    download = api.get(f"/api/v1/download/{token}")
    assert download.status_code == 200
    assert len(download.content) > 100
    assert api.get(f"/api/v1/download/{token}").status_code == 404  # single use

    verify = api.post(
        "/api/v1/verify",
        files={"file": ("clean.pdf", download.content, "application/pdf")},
    )
    assert verify.status_code == 200
    assert verify.json()["status"] in {"passed", "incomplete"}


def test_report_endpoint_has_no_values(sample_pdf, pii):
    api = client()
    with sample_pdf.open("rb") as handle:
        response = api.post(
            "/api/v1/report",
            files={"file": ("invoice.pdf", handle, "application/pdf")},
        )
    assert response.status_code == 200
    payload = response.json()
    assert payload["entities_detected"] > 0
    assert pii["email"] not in json.dumps(payload)
    assert payload["entities_redacted"] == 0


def test_api_key_is_enforced(sample_pdf):
    api = client(settings=Settings(api_key="topsecret"))
    with sample_pdf.open("rb") as handle:
        unauthorized = api.post(
            "/api/v1/scan", files={"file": ("doc.pdf", handle, "application/pdf")}
        )
    assert unauthorized.status_code == 401

    with sample_pdf.open("rb") as handle:
        authorized = api.post(
            "/api/v1/scan",
            files={"file": ("doc.pdf", handle, "application/pdf")},
            headers={"x-api-key": "topsecret"},
        )
    assert authorized.status_code == 200


def test_invalid_upload_is_rejected(tmp_path):
    api = client()
    bad = tmp_path / "broken.pdf"
    bad.write_bytes(b"not a pdf")
    with bad.open("rb") as handle:
        response = api.post(
            "/api/v1/scan", files={"file": ("broken.pdf", handle, "application/pdf")}
        )
    assert response.status_code == 400


def test_rule_validation_endpoint():
    api = client()
    content = b"rules:\n  - name: emp\n    pattern: 'EMP-\\\\d{6}'\n"
    response = api.post(
        "/api/v1/rules/validate", files={"file": ("rules.yaml", content, "application/yaml")}
    )
    assert response.status_code == 200
    assert response.json()["names"] == ["emp"]
