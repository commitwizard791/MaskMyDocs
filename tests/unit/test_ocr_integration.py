"""OCR integration tested with a deterministic fake engine.

Tesseract is not required in CI for these tests: the processor/OCR contract is
what matters, and the fake engine exercises coordinates, refinement, image
painting and PDF page flattening without depending on a system binary.
"""

from __future__ import annotations

import pymupdf
from PIL import Image

from maskmydocs import MaskMyDocs
from maskmydocs.processors import image as image_module
from maskmydocs.processors import pdf as pdf_module
from maskmydocs.processors.ocr import OcrEngine, OcrLine, OcrResult, OcrWord

LINE_TEXT = "Email: rahul@example.com"
WORD_EMAIL_START = LINE_TEXT.index("rahul@example.com")


class FakeEngine(OcrEngine):
    name = "fake"

    def available(self) -> bool:
        return True

    def run(self, image, language: str = "eng") -> OcrResult:
        words = [
            OcrWord(text="Email:", start=0, end=6, bbox=(20.0, 30.0, 80.0, 50.0), confidence=95),
            OcrWord(
                text="rahul@example.com",
                start=WORD_EMAIL_START,
                end=len(LINE_TEXT),
                bbox=(90.0, 30.0, 300.0, 50.0),
                confidence=92,
            ),
        ]
        line = OcrLine(text=LINE_TEXT, bbox=(20.0, 30.0, 300.0, 50.0), words=words)
        return OcrResult(
            text=LINE_TEXT,
            lines=[line],
            engine="fake",
            language=language,
            mean_confidence=93.5,
        )


def test_image_ocr_scan_and_region_accurate_redaction(tmp_path, monkeypatch):
    monkeypatch.setattr(image_module, "get_engine", lambda name="auto": FakeEngine())
    source = tmp_path / "scan.png"
    Image.new("RGB", (600, 300), "white").save(source)

    engine = MaskMyDocs(ocr=True)
    scan = engine.scan(source)
    assert scan.text_source == "ocr"
    email = next(item for item in scan.detections if item.entity_type.value == "EMAIL")
    assert email.bbox == (90.0, 30.0, 300.0, 50.0)  # word-level, not the whole line

    output = tmp_path / "scan_redacted.png"
    result = engine.redact(source, output, detections=[email], verify=False)
    assert result.entities_redacted == 1
    with Image.open(output) as cleaned:
        assert cleaned.getpixel((150, 40))[:3] == (0, 0, 0)
        assert cleaned.getpixel((10, 10))[:3] == (255, 255, 255)


def test_pdf_scanned_page_is_flattened(tmp_path, monkeypatch):
    monkeypatch.setattr(pdf_module, "get_engine", lambda name="auto": FakeEngine())
    source = tmp_path / "scan.pdf"
    document = pymupdf.open()
    page = document.new_page()
    page.draw_rect(page.rect, color=None, fill=(1, 1, 1))
    document.save(source)
    document.close()

    engine = MaskMyDocs(ocr=True, dpi=72)
    scan = engine.scan(source)
    assert scan.document.ocr_used
    assert any(item.entity_type.value == "EMAIL" for item in scan.detections)

    output = tmp_path / "scan_redacted.pdf"
    result = engine.redact(source, output)
    assert result.entities_redacted >= 1
    with pymupdf.open(output) as cleaned:
        assert cleaned[0].get_text("text").strip() == ""
        assert cleaned[0].get_images(full=True)  # page replaced by sanitized pixels
    assert result.verification is not None
    assert result.verification.manual_review_required
