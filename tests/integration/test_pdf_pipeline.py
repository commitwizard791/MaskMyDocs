"""End-to-end PDF scanning, permanent redaction and verification."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pymupdf
import pytest

from maskmydocs import MaskMyDocs
from maskmydocs.errors import DocumentError


def output_text(path: Path) -> str:
    with pymupdf.open(path) as document:
        return "\n".join(page.get_text("text") for page in document)


def test_scan_finds_expected_entities(sample_pdf, pii):
    result = MaskMyDocs().scan(sample_pdf)
    counts = result.counts_by_type
    for entity in ("EMAIL", "AADHAAR", "PAN", "IFSC", "GSTIN", "UPI_ID", "IN_BANK_ACCOUNT", "ADDRESS"):
        assert entity in counts, f"{entity} missing from {counts}"
    assert result.document.page_count == 1
    assert result.privacy.readiness == "review_required"


def test_redaction_removes_values_permanently(sample_pdf, tmp_path, pii):
    output = tmp_path / "invoice_redacted.pdf"
    result = MaskMyDocs().redact(sample_pdf, output)
    text = output_text(output)

    for detection in result.detections:
        assert detection.value not in text, detection.entity_type
    assert pii["email"] not in text
    assert pii["ifsc"] not in text
    assert result.verification is not None
    assert result.verification.status == "passed"
    assert result.verification.residual_entities == 0
    assert output.exists() and output.stat().st_size > 0


def test_metadata_is_scrubbed(sample_pdf, tmp_path):
    output = tmp_path / "clean.pdf"
    MaskMyDocs().redact(sample_pdf, output)
    with pymupdf.open(output) as document:
        metadata = document.metadata
    assert not metadata.get("author")
    assert not metadata.get("title")
    assert metadata.get("producer") == "MaskMyDocs"


def test_original_is_never_modified(sample_pdf, tmp_path):
    before = hashlib.sha256(sample_pdf.read_bytes()).hexdigest()
    MaskMyDocs().redact(sample_pdf, tmp_path / "out.pdf")
    after = hashlib.sha256(sample_pdf.read_bytes()).hexdigest()
    assert before == after


def test_refuses_to_overwrite_original(sample_pdf):
    with pytest.raises(DocumentError):
        MaskMyDocs().redact(sample_pdf, sample_pdf)


def test_passport_has_no_values(sample_pdf, tmp_path, pii):
    output = tmp_path / "doc.pdf"
    result = MaskMyDocs().redact(sample_pdf, output)
    payload = json.dumps(result.passport.model_dump(mode="json"))
    for key in ("email", "pan", "ifsc", "upi"):
        assert pii[key] not in payload
    assert pii["aadhaar"] not in payload.replace(" ", "")
    assert result.passport.entities_detected == len(result.detections)
    assert result.passport.verification_status == "passed"


def test_verification_detects_untouched_copy(sample_pdf):
    """A copy of the original is exactly what verification must reject."""
    report = MaskMyDocs().verify(sample_pdf, source=sample_pdf)
    assert report.status == "failed"
    assert report.residual_entities > 0
    assert report.check("residual_values").status == "failed"


def test_verify_without_source_is_incomplete(sample_pdf, tmp_path):
    output = tmp_path / "clean.pdf"
    MaskMyDocs().redact(sample_pdf, output)
    report = MaskMyDocs().verify(output)
    assert report.status == "incomplete"
    assert report.check("residual_values").status == "incomplete"
    assert report.check("metadata").status == "passed"


def test_policy_preserves_names(sample_pdf, tmp_path, pii):
    output = tmp_path / "resume_style.pdf"
    MaskMyDocs().redact(sample_pdf, output, policy="resume_sharing")
    text = output_text(output)
    assert pii["name"] in text  # PERSON preserved by the resume policy
    assert pii["email"] not in text
    assert pii["aadhaar"] not in text.replace(" ", "")


def test_label_and_partial_mask_styles(sample_pdf, tmp_path):
    label_output = tmp_path / "label.pdf"
    MaskMyDocs().redact(sample_pdf, label_output, entities=["EMAIL"], style="label")
    assert "[EMAIL REDACTED]" in output_text(label_output)

    mask_output = tmp_path / "mask.pdf"
    MaskMyDocs().redact(sample_pdf, mask_output, entities=["IN_MOBILE"], style="partial_mask")
    text = output_text(mask_output)
    assert "210" in text  # format-preserving mask keeps the last three characters
    assert "98765" not in text


def test_pseudonym_is_consistent_across_files(sample_pdf, sample_text, tmp_path):
    engine = MaskMyDocs()
    out_pdf = tmp_path / "a.pdf"
    out_txt = tmp_path / "b.txt"
    engine.redact(sample_pdf, out_pdf, entities=["PERSON"], style="pseudonym")
    engine.redact(sample_text, out_txt, entities=["PERSON"], style="pseudonym")
    assert "PERSON_001" in output_text(out_pdf)
    assert "PERSON_001" in out_txt.read_text(encoding="utf-8")


def test_manual_region_redaction(sample_pdf, tmp_path):
    output = tmp_path / "region.pdf"
    result = MaskMyDocs().redact_regions(
        sample_pdf, output, [(1, (60, 60, 480, 90))], style="black_box"
    )
    assert result.entities_redacted == 1
    assert output.exists()


def test_unsupported_extension(tmp_path):
    from maskmydocs.errors import UnsupportedFormatError

    path = tmp_path / "file.zip"
    path.write_bytes(b"PK\x03\x04")
    with pytest.raises(UnsupportedFormatError):
        MaskMyDocs().scan(path)
