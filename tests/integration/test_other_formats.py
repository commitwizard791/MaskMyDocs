"""DOCX, TXT, CSV and XLSX pipelines plus batch processing."""

from __future__ import annotations

import zipfile
from pathlib import Path

import docx
import openpyxl

from maskmydocs import MaskMyDocs
from maskmydocs.processors.docx import DocxProcessor
from tests.conftest import inject_docx_parts


def docx_text(path: Path) -> str:
    document = docx.Document(str(path))
    body = "\n".join(paragraph.text for paragraph in document.paragraphs)
    cells = "\n".join(
        cell.text for table in document.tables for row in table.rows for cell in row.cells
    )
    return f"{body}\n{cells}"


def test_docx_scan_and_redact(sample_docx, tmp_path, pii):
    scan = MaskMyDocs().scan(sample_docx)
    assert {"EMAIL", "AADHAAR", "PAN"} <= set(scan.counts_by_type)

    output = tmp_path / "resume_redacted.docx"
    result = MaskMyDocs().redact(sample_docx, output, policy="resume_sharing")
    text = docx_text(output)

    assert pii["email"] not in text
    assert pii["aadhaar"] not in text.replace(" ", "")
    assert pii["pan"] not in text
    assert pii["name"] in text  # preserved by policy
    reopened = docx.Document(str(output))
    assert reopened.core_properties.author == ""
    assert reopened.core_properties.last_modified_by == ""
    assert result.verification.status == "passed"


def test_docx_comments_and_app_properties_removed(sample_docx, tmp_path):
    inject_docx_parts(sample_docx)
    processor = DocxProcessor()
    findings = processor.inspect_hidden(sample_docx)
    kinds = {item.kind for item in findings}
    assert "comments" in kinds
    assert any(kind.startswith("app_property") for kind in kinds)

    output = tmp_path / "stripped.docx"
    result = MaskMyDocs().redact(sample_docx, output)
    assert result.verification.status == "passed"

    with zipfile.ZipFile(output) as archive:
        names = archive.namelist()
        assert not any(name.startswith("word/comments") for name in names)
        app_xml = archive.read("docProps/app.xml").decode("utf-8")
        assert "Example Corp" not in app_xml
        assert "Rahul Sharma" not in app_xml
        assert "MaskMyDocs" in app_xml
        rels = archive.read("word/_rels/document.xml.rels").decode("utf-8")
        assert "comments.xml" not in rels
    docx.Document(str(output))  # package still opens


def test_text_redaction(sample_text, tmp_path, pii):
    output = tmp_path / "notes_redacted.txt"
    result = MaskMyDocs().redact(sample_text, output)
    text = output.read_text(encoding="utf-8")
    assert pii["email"] not in text
    assert pii["pan"] not in text
    assert pii["card"] not in text
    assert pii["aadhaar"] not in text.replace(" ", "")
    assert result.verification.status == "passed"


def test_csv_redaction(tmp_path, pii):
    source = tmp_path / "data.csv"
    source.write_text(
        f"name,email,pan\n{pii['name']},{pii['email']},{pii['pan']}\n", encoding="utf-8"
    )
    output = tmp_path / "data_redacted.csv"
    result = MaskMyDocs().redact(source, output)
    text = output.read_text(encoding="utf-8")
    assert pii["email"] not in text
    assert pii["pan"] not in text
    assert result.verification.status == "passed"


def test_xlsx_redaction_and_metadata(tmp_path, pii):
    source = tmp_path / "book.xlsx"
    workbook = openpyxl.Workbook()
    sheet = workbook.active
    sheet["A1"] = "Email"
    sheet["B1"] = pii["email"]
    sheet["A2"] = "PAN"
    sheet["B2"] = pii["pan"]
    workbook.properties.creator = pii["name"]
    workbook.save(source)

    output = tmp_path / "book_redacted.xlsx"
    result = MaskMyDocs().redact(source, output)
    reopened = openpyxl.load_workbook(output)
    values = [cell.value for row in reopened.active.iter_rows() for cell in row]
    assert pii["email"] not in values
    assert pii["pan"] not in values
    assert not reopened.properties.creator
    assert result.verification.status == "passed"


def test_batch_processes_directory(tmp_path, pii):
    folder = tmp_path / "batch"
    folder.mkdir()
    (folder / "a.txt").write_text(f"Email {pii['email']}\n", encoding="utf-8")
    (folder / "b.txt").write_text(f"PAN {pii['pan']}\n", encoding="utf-8")
    (folder / "skip.bin").write_bytes(b"\x00\x01")

    result = MaskMyDocs().batch(folder, folder / "out")
    assert result.processed == 2
    assert result.failures == 0
    for item in result.items:
        assert Path(item.output).exists()
        assert pii["email"] not in Path(item.output).read_text(encoding="utf-8")
        assert pii["pan"] not in Path(item.output).read_text(encoding="utf-8")


def test_entities_filter_limits_detection(sample_text, tmp_path, pii):
    output = tmp_path / "email_only.txt"
    MaskMyDocs().redact(sample_text, output, entities=["EMAIL"])
    text = output.read_text(encoding="utf-8")
    assert pii["email"] not in text
    assert pii["pan"] in text  # not selected, so untouched


def test_inspect_reports_risk(sample_pdf):
    report = MaskMyDocs().inspect(sample_pdf)
    assert report.risk_level == "high"
    assert report.counts_by_type
    payload = report.to_public_dict()
    assert all("value" not in detection for detection in payload["detections"])
