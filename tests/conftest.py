"""Shared fixtures: synthetic documents containing known PII."""

from __future__ import annotations

import sys
import zipfile
from pathlib import Path

import pymupdf
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from maskmydocs.detectors.india.validators import (  # noqa: E402
    gstin_checksum,
    luhn_validate,
    verhoeff_checksum,
)


def _luhn_complete(prefix: str) -> str:
    for digit in range(10):
        candidate = f"{prefix}{digit}"
        if luhn_validate(candidate):
            return candidate
    raise AssertionError("no valid luhn completion")


@pytest.fixture(scope="session")
def identifiers() -> dict[str, str]:
    base = "23456789012"
    aadhaar = base + str(verhoeff_checksum(base))
    gstin_prefix = "27AAPFU0939F1Z"
    return {
        "aadhaar": aadhaar,
        "aadhaar_pretty": f"{aadhaar[:4]} {aadhaar[4:8]} {aadhaar[8:]}",
        "gstin": gstin_prefix + gstin_checksum(gstin_prefix),
        "card": _luhn_complete("4539578763621"),
    }


@pytest.fixture
def pii(identifiers) -> dict[str, str]:
    return {
        "name": "Rahul Sharma",
        "email": "rahul.sharma@example.com",
        "mobile": "+91 98765 43210",
        "pan": "ABCPD1234E",
        "ifsc": "HDFC0001234",
        "upi": "rahul@okhdfcbank",
        "account": "123456789012",
        "address": "42 MG Road, Pune 411001",
        **identifiers,
    }


def build_pdf(path: Path, pii: dict[str, str]) -> Path:
    document = pymupdf.open()
    page = document.new_page()
    lines = [
        "MaskMyDocs synthetic invoice",
        f"Name: {pii['name']}",
        f"Email: {pii['email']}",
        f"Mobile: {pii['mobile']}",
        f"Aadhaar: {pii['aadhaar_pretty']}",
        f"PAN: {pii['pan']}",
        f"IFSC: {pii['ifsc']}",
        f"GSTIN: {pii['gstin']}",
        f"UPI: {pii['upi']}",
        f"Account No: {pii['account']}",
        f"Address: {pii['address']}",
    ]
    for index, line in enumerate(lines):
        page.insert_text((72, 72 + index * 18), line)
    document.set_metadata(
        {
            "author": pii["name"],
            "creator": "Synthetic Generator",
            "producer": "MaskMyDocs tests",
            "title": "Invoice",
        }
    )
    document.save(path)
    document.close()
    return path


@pytest.fixture
def sample_pdf(tmp_path: Path, pii) -> Path:
    return build_pdf(tmp_path / "invoice.pdf", pii)


@pytest.fixture
def sample_text(tmp_path: Path, pii) -> Path:
    path = tmp_path / "notes.txt"
    path.write_text(
        f"Name: {pii['name']}\n"
        f"Contact {pii['email']} or {pii['mobile']}.\n"
        f"PAN {pii['pan']} and Aadhaar {pii['aadhaar_pretty']}.\n"
        f"Card {pii['card']} expires soon.\n",
        encoding="utf-8",
    )
    return path


@pytest.fixture
def sample_docx(tmp_path: Path, pii) -> Path:
    import docx

    path = tmp_path / "resume.docx"
    document = docx.Document()
    document.add_heading("Resume", 0)
    document.add_paragraph(f"Name: {pii['name']}")
    document.add_paragraph(f"Email: {pii['email']}")
    document.add_paragraph(f"Mobile: {pii['mobile']}")
    document.add_paragraph(f"Aadhaar: {pii['aadhaar_pretty']}")
    table = document.add_table(rows=1, cols=2)
    table.rows[0].cells[0].text = "PAN"
    table.rows[0].cells[1].text = pii["pan"]
    document.core_properties.author = pii["name"]
    document.core_properties.last_modified_by = "Rahul"
    document.save(path)
    return path


def inject_docx_parts(path: Path) -> None:
    """Add a comment part and a populated app.xml to exercise hidden-content cleanup."""
    replacement_app = (
        b'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        b'<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties">'
        b"<Company>Example Corp</Company><Manager>Rahul Sharma</Manager></Properties>"
    )
    comments = (
        b'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        b'<w:comments xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        b'<w:comment w:id="1" w:author="Rahul Sharma"><w:p><w:r><w:t>confidential note</w:t>'
        b"</w:r></w:p></w:comment></w:comments>"
    )
    with zipfile.ZipFile(path) as archive:
        entries = {item.filename: archive.read(item.filename) for item in archive.infolist()}
    entries["docProps/app.xml"] = replacement_app
    entries["word/comments.xml"] = comments
    rels = entries["word/_rels/document.xml.rels"].decode("utf-8")
    rels = rels.replace(
        "</Relationships>",
        '<Relationship Id="rIdComments" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/comments" '
        'Target="comments.xml"/></Relationships>',
    )
    entries["word/_rels/document.xml.rels"] = rels.encode("utf-8")
    content_types = entries["[Content_Types].xml"].decode("utf-8")
    if "comments+xml" not in content_types:
        content_types = content_types.replace(
            "</Types>",
            '<Override PartName="/word/comments.xml" ContentType="application/vnd.openxmlformats-'
            'officedocument.wordprocessingml.comments+xml"/></Types>',
        )
    entries["[Content_Types].xml"] = content_types.encode("utf-8")
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, blob in entries.items():
            archive.writestr(name, blob)
