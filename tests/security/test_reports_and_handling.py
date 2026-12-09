"""Security properties: no value leaks, safe failures, original protection."""

from __future__ import annotations

import json

import pytest

from maskmydocs import MaskMyDocs
from maskmydocs.errors import DocumentError, MaskMyDocsError


def test_scan_public_output_is_masked(sample_pdf, pii):
    payload = json.dumps(MaskMyDocs().scan(sample_pdf).to_public_dict())
    for key in ("email", "pan", "ifsc", "upi", "address"):
        assert pii[key] not in payload
    assert pii["aadhaar"] not in payload.replace(" ", "")
    assert "masked_value" in payload


def test_risk_report_is_masked(sample_pdf, pii):
    payload = json.dumps(MaskMyDocs().inspect(sample_pdf).to_public_dict())
    for key in ("email", "pan", "ifsc", "upi"):
        assert pii[key] not in payload


def test_redaction_result_public_dict_is_masked(sample_pdf, tmp_path, pii):
    result = MaskMyDocs().redact(sample_pdf, tmp_path / "out.pdf")
    payload = json.dumps(result.to_public_dict())
    for key in ("email", "pan", "ifsc", "upi"):
        assert pii[key] not in payload


def test_malformed_document_raises_document_error(tmp_path):
    path = tmp_path / "broken.pdf"
    path.write_bytes(b"%PDF-1.4 this is not really a pdf")
    with pytest.raises(DocumentError):
        MaskMyDocs().scan(path)
    with pytest.raises(MaskMyDocsError):
        MaskMyDocs().redact(path, tmp_path / "out.pdf")


def test_empty_file_rejected(tmp_path):
    path = tmp_path / "empty.txt"
    path.write_text("", encoding="utf-8")
    with pytest.raises(DocumentError):
        MaskMyDocs().scan(path)


def test_size_limit_enforced(tmp_path):
    path = tmp_path / "big.txt"
    path.write_bytes(b"a" * (2 * 1024 * 1024))
    engine = MaskMyDocs(max_file_size_mb=1)
    with pytest.raises(DocumentError):
        engine.scan(path)
