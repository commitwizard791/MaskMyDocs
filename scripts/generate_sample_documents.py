"""Generate synthetic sample documents for demos, docs and benchmarks.

Every value is invented. Identifiers use checksum-valid formats so the
validators can be exercised end to end, but none of them belong to a real
person, account or organisation.

Usage::

    python scripts/generate_sample_documents.py
    python scripts/generate_sample_documents.py --output-dir /tmp/demo
"""

from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import pymupdf  # noqa: E402

from maskmydocs.detectors.india.validators import (  # noqa: E402
    gstin_checksum,
    luhn_validate,
    verhoeff_checksum,
)

SAMPLE = {
    "name": "Rahul Sharma",
    "email": "rahul.sharma@example.com",
    "mobile": "+91 98765 43210",
    "pan": "ABCPD1234E",
    "ifsc": "HDFC0001234",
    "upi": "rahul@okhdfcbank",
    "account": "123456789012",
    "address": "42 MG Road, Pune 411001",
    "company": "Example Trading Pvt Ltd",
    "dob": "12/04/1990",
}


def _luhn_complete(prefix: str) -> str:
    for digit in range(10):
        candidate = f"{prefix}{digit}"
        if luhn_validate(candidate):
            return candidate
    raise AssertionError("no luhn completion found")


def _identifiers() -> dict[str, str]:
    base = "23456789012"
    aadhaar = base + str(verhoeff_checksum(base))
    gstin_prefix = "27AAPFU0939F1Z"
    return {
        "aadhaar": aadhaar,
        "aadhaar_pretty": f"{aadhaar[:4]} {aadhaar[4:8]} {aadhaar[8:]}",
        "gstin": gstin_prefix + gstin_checksum(gstin_prefix),
        "card": _luhn_complete("4539578763621"),
    }


def _invoice_lines(ids: dict[str, str]) -> list[str]:
    return [
        "MaskMyDocs synthetic invoice - all values are fake",
        f"Customer: {SAMPLE['name']}",
        f"Email: {SAMPLE['email']}   Mobile: {SAMPLE['mobile']}",
        f"Address: {SAMPLE['address']}",
        f"Aadhaar: {ids['aadhaar_pretty']}",
        f"PAN: {SAMPLE['pan']}",
        f"GSTIN: {ids['gstin']}",
        f"IFSC: {SAMPLE['ifsc']}   UPI: {SAMPLE['upi']}",
        f"Account No: {SAMPLE['account']}",
        f"Card: {ids['card']}   Date of birth: {SAMPLE['dob']}",
        "Line item 1 - consulting services ......... 12000.00",
        "Line item 2 - document review ............  4500.00",
        "Total .................................... 16500.00",
    ]


def make_pdf(path: Path, pages: int = 1) -> Path:
    ids = _identifiers()
    document = pymupdf.open()
    for _ in range(pages):
        page = document.new_page()
        for index, line in enumerate(_invoice_lines(ids)):
            page.insert_text((56, 72 + index * 18), line, fontsize=10)
    document.set_metadata(
        {
            "author": SAMPLE["name"],
            "creator": "Synthetic Generator",
            "producer": "MaskMyDocs samples",
            "title": "Synthetic invoice",
            "subject": "Demo document containing invented identifiers",
        }
    )
    document.save(path)
    document.close()
    return path


def make_text(path: Path, repeats: int = 40) -> Path:
    ids = _identifiers()
    lines = [f"# Synthetic notes, block {block + 1}" for block in range(repeats)]
    for _block in range(repeats):
        lines.extend(_invoice_lines(ids))
        lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


def make_csv(path: Path) -> Path:
    rows = [
        ["name", "email", "mobile", "pan", "aadhaar", "city"],
        [
            SAMPLE["name"],
            SAMPLE["email"],
            SAMPLE["mobile"],
            SAMPLE["pan"],
            _identifiers()["aadhaar_pretty"],
            "Pune",
        ],
        ["Priya Nair", "priya.nair@example.org", "+91 90000 11111", "XYZPD9876K", "", "Kochi"],
        ["Amit Verma", "amit.verma@example.net", "+91 90111 22222", "LMNPV4567R", "", "Delhi"],
    ]
    with path.open("w", newline="", encoding="utf-8") as handle:
        csv.writer(handle).writerows(rows)
    return path


def make_xlsx(path: Path) -> Path:
    from openpyxl import Workbook

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Ledger"
    ids = _identifiers()
    sheet.append(["Customer", "Email", "Mobile", "PAN", "Aadhaar", "Amount"])
    sheet.append(
        [
            SAMPLE["name"],
            SAMPLE["email"],
            SAMPLE["mobile"],
            SAMPLE["pan"],
            ids["aadhaar_pretty"],
            16500,
        ]
    )
    sheet.append(["Priya Nair", "priya.nair@example.org", "+91 90000 11111", "XYZPD9876K", "", 7200])
    workbook.properties.creator = SAMPLE["name"]
    workbook.properties.lastModifiedBy = SAMPLE["name"]
    workbook.save(path)
    return path


def make_docx(path: Path) -> Path:
    import docx

    document = docx.Document()
    document.add_heading("Resume - synthetic sample", level=0)
    document.add_paragraph(f"Name: {SAMPLE['name']}")
    document.add_paragraph(f"Email: {SAMPLE['email']}")
    document.add_paragraph(f"Mobile: {SAMPLE['mobile']}")
    document.add_paragraph(f"Address: {SAMPLE['address']}")
    document.add_paragraph(f"Aadhaar: {_identifiers()['aadhaar_pretty']}")
    document.add_paragraph("Skills: Python, document processing, privacy engineering")
    document.add_paragraph("Experience: 6 years building data tooling")
    table = document.add_table(rows=2, cols=2)
    table.rows[0].cells[0].text = "PAN"
    table.rows[0].cells[1].text = SAMPLE["pan"]
    table.rows[1].cells[0].text = "IFSC"
    table.rows[1].cells[1].text = SAMPLE["ifsc"]
    document.core_properties.author = SAMPLE["name"]
    document.core_properties.last_modified_by = SAMPLE["name"]
    document.core_properties.comments = "Synthetic sample generated by MaskMyDocs"
    document.save(path)
    return path


def make_image(pdf_source: Path, destination: Path, dpi: int = 120) -> Path:
    """Rasterise a synthetic page so it behaves like a scan (no text layer)."""
    with pymupdf.open(pdf_source) as document:
        page = document[0]
        pixmap = page.get_pixmap(dpi=dpi)
        pixmap.save(destination)
    return destination


def generate(output_dir: Path) -> list[Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    pdf = make_pdf(output_dir / "sample_invoice.pdf", pages=1)
    files = [
        pdf,
        make_text(output_dir / "sample_notes.txt"),
        make_csv(output_dir / "sample_contacts.csv"),
        make_xlsx(output_dir / "sample_ledger.xlsx"),
        make_docx(output_dir / "sample_resume.docx"),
        make_image(pdf, output_dir / "sample_scanned_page.png"),
    ]
    return files


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=ROOT / "examples" / "sample_documents",
        help="Where to write the synthetic files",
    )
    args = parser.parse_args()
    for path in generate(args.output_dir):
        print(f"wrote {path} ({path.stat().st_size} bytes)")
    print("\nAll identifiers are synthetic. Redacted output belongs outside this folder.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
