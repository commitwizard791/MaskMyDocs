"""PDF extraction, permanent redaction, metadata scrubbing and inspection."""

from __future__ import annotations

import io
from pathlib import Path

import pymupdf
from PIL import Image, ImageDraw

from maskmydocs.errors import DocumentError
from maskmydocs.models.document import (
    DocumentMetadata,
    ExtractedDocument,
    RedactionOperation,
    TextUnit,
)
from maskmydocs.models.entities import RedactionStyle
from maskmydocs.models.results import HiddenContentFinding
from maskmydocs.processors.base import (
    DocumentProcessor,
    ProcessorOptions,
    RedactionItem,
    RedactionOutcome,
)
from maskmydocs.processors.ocr import get_engine, preprocess_image

Image.MAX_IMAGE_PIXELS = 250_000_000


class PdfProcessor(DocumentProcessor):
    """Handles digital PDFs and scanned PDFs (with OCR enabled)."""

    format = "pdf"
    extensions = {".pdf"}

    def __init__(self, options: ProcessorOptions | None = None) -> None:
        super().__init__(options)

    def supports_ocr(self) -> bool:
        return True

    def validate(self, source: Path) -> list[str]:
        warnings = super().validate(source)
        try:
            with pymupdf.open(source) as document:
                if document.needs_pass:
                    raise DocumentError(f"{source.name} is password protected")
                len(document)
        except DocumentError:
            raise
        except Exception as exc:
            raise DocumentError(f"{source.name} is not a readable PDF: {exc}") from exc
        return warnings

    def page_count(self, source: Path) -> int:
        with pymupdf.open(source) as doc:
            return len(doc)

    def extract(self, source: Path) -> ExtractedDocument:
        self.validate(source)
        units: list[TextUnit] = []
        warnings: list[str] = []
        ocr_used = False
        text_source = "native"
        ocr_quality: dict[str, float] = {}

        with pymupdf.open(source) as doc:
            if doc.needs_pass:
                raise PermissionError(f"{source.name} is password protected")
            total = len(doc)
            limit = min(total, self.options.max_pages)
            if total > limit:
                warnings.append(
                    f"Only the first {limit} of {total} pages were processed (max_pages limit)."
                )
            engine = get_engine(self.options.ocr_engine) if self.options.ocr else None

            for page_index in range(limit):
                page = doc[page_index]
                page_no = page_index + 1
                native_text = page.get_text("text")
                needs_ocr = len(native_text.strip()) < 24
                if needs_ocr and self.options.ocr and engine is not None and engine.available():
                    language = self.options.ocr_languages[0]
                    try:
                        pix = page.get_pixmap(dpi=self.options.dpi)
                        image = Image.open(io.BytesIO(pix.tobytes("png")))
                        result = engine.run(preprocess_image(image), language=language)
                    except Exception as exc:  # OCR backend failure must not hide the page
                        warnings.append(f"OCR failed on page {page_no}: {exc}")
                        result = None
                    if result is not None and result.text.strip():
                        ocr_used = True
                        text_source = "mixed" if native_text.strip() else "ocr"
                        ocr_quality[page_no] = round(result.mean_confidence, 1)
                        warnings.extend(f"Page {page_no}: {item}" for item in result.warnings)
                        scale = 72.0 / self.options.dpi
                        for line in result.lines:
                            if not line.text.strip():
                                continue
                            words = [
                                {
                                    "text": word.text,
                                    "start": word.start,
                                    "end": word.end,
                                    "bbox": tuple(value * scale for value in word.bbox),
                                }
                                for word in line.words
                            ]
                            bbox = tuple(value * scale for value in line.bbox)
                            units.append(
                                TextUnit(
                                    index=len(units),
                                    page=page_no,
                                    text=line.text,
                                    bbox=bbox,  # type: ignore[arg-type]
                                    locator={
                                        "kind": "ocr_line",
                                        "page_index": page_index,
                                        "words": words,
                                    },
                                )
                            )
                        continue
                if needs_ocr:
                    if self.options.ocr and engine is not None and not engine.available():
                        warnings.append(
                            f"Page {page_no} has no text layer and OCR is unavailable; "
                            "it was not scanned. Install Tesseract or use manual redaction."
                        )
                    elif not self.options.ocr:
                        warnings.append(
                            f"Page {page_no} has little or no selectable text; "
                            "enable OCR to scan it."
                        )
                units.append(
                    TextUnit(
                        index=len(units),
                        page=page_no,
                        text=native_text,
                        locator={"kind": "page", "page_index": page_index},
                    )
                )

        return ExtractedDocument(
            path=source,
            format="pdf",
            page_count=total,
            units=units,
            text_source=text_source,
            has_selectable_text=any(
                unit.text.strip() and unit.locator.get("kind") == "page" for unit in units
            ),
            ocr_used=ocr_used,
            warnings=warnings,
            ocr_quality=ocr_quality,
        )

    def _fill(self, style: RedactionStyle) -> tuple[float, float, float]:
        if style == RedactionStyle.BLACK_BOX:
            return (0.0, 0.0, 0.0)
        return (1.0, 1.0, 1.0)

    def redact(
        self,
        source: Path,
        destination: Path,
        items: list[RedactionItem],
        style: RedactionStyle,
    ) -> RedactionOutcome:
        outcome = RedactionOutcome()
        if style in {RedactionStyle.BLUR, RedactionStyle.PIXELATE}:
            outcome.warnings.append(
                f"{style.value} is not applied to PDF text layers; black-box removal was used."
            )
            style = RedactionStyle.BLACK_BOX
        note = self._occlusion_style_note(style)
        if note:
            outcome.warnings.append(note)

        with pymupdf.open(source) as doc:
            grouped: dict[int, list[RedactionItem]] = {}
            for item in items:
                grouped.setdefault(int(item.detection.page), []).append(item)

            # Rasterised (image-only) pages are flattened so pixels are destroyed.
            self._flatten_scanned_pages(doc, grouped, style, outcome)

            for page_no, page_items in sorted(grouped.items()):
                if not 1 <= page_no <= len(doc):
                    for item in page_items:
                        outcome.operations.append(
                            RedactionOperation(
                                detection_id=item.detection.id,
                                entity_type=item.detection.entity_type.value,
                                page=page_no,
                                applied=False,
                                mechanism="pdf_redact",
                                note="page does not exist in source",
                            )
                        )
                    continue
                page = doc[page_no - 1]
                if not page.get_text("text").strip() and page.get_images():
                    continue  # already flattened
                rects_by_item: list[tuple[RedactionItem, list[pymupdf.Rect]]] = []
                for item in page_items:
                    rects: list[pymupdf.Rect] = []
                    if item.detection.bbox is not None:
                        rects.append(pymupdf.Rect(item.detection.bbox))
                    else:
                        rects.extend(page.search_for(item.detection.value))
                        if not rects and "\n" in item.detection.value:
                            for part in item.detection.value.splitlines():
                                rects.extend(page.search_for(part.strip()))
                    rects = [rect for rect in rects if not rect.is_empty]
                    rects_by_item.append((item, rects))
                    for rect in rects:
                        page.add_redact_annot(rect, fill=self._fill(style))

                if any(rects for _, rects in rects_by_item):
                    page.apply_redactions(
                        images=pymupdf.PDF_REDACT_IMAGE_NONE,
                        graphics=pymupdf.PDF_REDACT_LINE_ART_NONE,
                    )

                for item, rects in rects_by_item:
                    if not rects:
                        outcome.operations.append(
                            RedactionOperation(
                                detection_id=item.detection.id,
                                entity_type=item.detection.entity_type.value,
                                page=page_no,
                                applied=False,
                                mechanism="pdf_redact",
                                note="value could not be located in the page text layer",
                            )
                        )
                        continue
                    if item.replacement:
                        for rect in rects:
                            self._insert_replacement(page, rect, item.replacement)
                    outcome.operations.append(
                        RedactionOperation(
                            detection_id=item.detection.id,
                            entity_type=item.detection.entity_type.value,
                            page=page_no,
                            applied=True,
                            mechanism="pdf_text_redaction",
                        )
                    )

            # Remove annotations, links and attachments that can leak content.
            for page in doc:
                try:
                    for annot in list(page.annots() or []):
                        page.delete_annot(annot)
                except Exception:
                    outcome.warnings.append("Some annotations could not be removed.")
                try:
                    for link in list(page.get_links() or []):
                        page.delete_link(link)
                except Exception:
                    pass
            for name in list(doc.embfile_names() or []):
                try:
                    doc.embfile_del(name)
                    outcome.hidden_content_handled.append(f"attachment:{name}")
                except Exception:
                    outcome.warnings.append("An embedded attachment could not be removed.")

            self._sanitize_metadata(doc, outcome)
            destination.parent.mkdir(parents=True, exist_ok=True)
            doc.save(
                destination,
                garbage=4,
                deflate=True,
                clean=True,
                deflate_images=True,
                deflate_fonts=True,
            )
        return outcome

    def _insert_replacement(self, page: pymupdf.Page, rect: pymupdf.Rect, text: str) -> None:
        try:
            font_size = max(4.0, min(9.0, rect.height * 0.75))
            page.insert_text(
                (rect.x0 + 1, rect.y1 - max(1.5, rect.height * 0.2)),
                text,
                fontsize=font_size,
                color=(0, 0, 0),
                render_mode=0,
            )
        except Exception:
            pass

    def _flatten_scanned_pages(
        self,
        doc: pymupdf.Document,
        grouped: dict[int, list[RedactionItem]],
        style: RedactionStyle,
        outcome: RedactionOutcome,
    ) -> None:
        """Rasterise image-only pages and burn redactions into the pixels.

        A rectangle over a scanned page hides but does not remove the original
        pixels. Flattening replaces the page with a new image where the covered
        pixels no longer exist. Structure (links, annotations, text layer) on
        these pages is intentionally lost and reported.
        """
        targets = []
        for page_no, page_items in grouped.items():
            if not 1 <= page_no <= len(doc):
                continue
            page = doc[page_no - 1]
            if page.get_text("text").strip():
                continue
            if not any(item.detection.bbox for item in page_items):
                continue
            targets.append((page_no, page_items, page))

        for page_no, page_items, page in sorted(targets, key=lambda entry: entry[0], reverse=True):
            if page.rotation:
                outcome.warnings.append(
                    f"Page {page_no} is rotated; OCR redaction was applied without rotation mapping."
                )
            pix = page.get_pixmap(dpi=self.options.dpi)
            image = Image.open(io.BytesIO(pix.tobytes("png"))).convert("RGB")
            scale = self.options.dpi / 72.0
            draw = ImageDraw.Draw(image)
            applied = 0
            for item in page_items:
                if item.detection.bbox is None:
                    continue
                x0, y0, x1, y1 = (value * scale for value in item.detection.bbox)
                box = (max(0, x0), max(0, y0), min(image.width, x1), min(image.height, y1))
                colour = (0, 0, 0) if style == RedactionStyle.BLACK_BOX else (255, 255, 255)
                draw.rectangle(box, fill=colour)
                if item.replacement:
                    draw.text((box[0] + 2, box[1] + 1), item.replacement, fill=(0, 0, 0))
                applied += 1
                outcome.operations.append(
                    RedactionOperation(
                        detection_id=item.detection.id,
                        entity_type=item.detection.entity_type.value,
                        page=page_no,
                        applied=True,
                        mechanism="pdf_rasterized_page",
                        note="image-only page flattened; page text layer replaced by sanitized image",
                    )
                )
            if not applied:
                continue
            buffer = io.BytesIO()
            image.save(buffer, format="PNG")
            width, height = page.rect.width, page.rect.height
            doc.delete_page(page_no - 1)
            new_page = doc.new_page(page_no - 1, width=width, height=height)
            new_page.insert_image(new_page.rect, stream=buffer.getvalue())
            outcome.warnings.append(
                f"Page {page_no} was image-only; it was rasterised so redacted pixels are "
                "permanently destroyed. Its original text layer and annotations are gone."
            )

    def _sanitize_metadata(self, doc: pymupdf.Document, outcome: RedactionOutcome) -> None:
        try:
            doc.set_metadata(
                {
                    "author": "",
                    "creator": "",
                    "producer": "MaskMyDocs",
                    "title": "",
                    "subject": "",
                    "keywords": "",
                    "creationDate": "",
                    "modDate": "",
                }
            )
            outcome.metadata_sanitized = True
        except Exception:
            outcome.warnings.append("PDF document metadata could not be fully cleared.")
        try:
            doc.del_xml_metadata()
        except Exception:
            outcome.warnings.append("PDF XMP metadata could not be removed.")
        try:
            doc.set_toc([])
        except Exception:
            pass

    def read_metadata(self, source: Path) -> DocumentMetadata:
        fields: dict[str, str] = {}
        xmp = None
        with pymupdf.open(source) as doc:
            for key, value in (doc.metadata or {}).items():
                if value:
                    fields[key] = str(value)
            try:
                xmp = doc.get_xml_metadata() or None
            except Exception:
                xmp = None
        return DocumentMetadata(fields=fields, xmp=xmp)

    def inspect_hidden(self, source: Path) -> list[HiddenContentFinding]:
        findings: list[HiddenContentFinding] = []
        with pymupdf.open(source) as doc:
            annotations = 0
            links = 0
            widgets = 0
            images = 0
            for page_index, page in enumerate(doc):
                page_no = page_index + 1
                try:
                    page_annots = list(page.annots() or [])
                except Exception:
                    page_annots = []
                for annot in page_annots:
                    annotations += 1
                    info = annot.info or {}
                    content = (info.get("content") or "").strip()
                    if content:
                        findings.append(
                            HiddenContentFinding(
                                kind="annotation_note",
                                detail=f"Annotation contains a note ({len(content)} characters).",
                                page=page_no,
                                risk="high",
                            )
                        )
                try:
                    links += len(list(page.get_links() or []))
                except Exception:
                    pass
                try:
                    widgets += len(list(page.widgets() or []))
                except Exception:
                    pass
                images += len(page.get_images(full=True))
                try:
                    blocks = page.get_text("dict").get("blocks", [])
                    page_rect = page.rect
                    for block in blocks:
                        bbox = pymupdf.Rect(block.get("bbox", (0, 0, 0, 0)))
                        if bbox.is_empty:
                            continue
                        if not page_rect.contains(bbox) and (
                            bbox.y0 < 0 or bbox.x0 < 0 or bbox.y1 > page_rect.y1 + 2
                        ):
                            findings.append(
                                HiddenContentFinding(
                                    kind="text_outside_page",
                                    detail="Text positioned outside the visible page area.",
                                    page=page_no,
                                    risk="high",
                                )
                            )
                            break
                except Exception:
                    pass

            if annotations:
                findings.append(
                    HiddenContentFinding(
                        kind="annotations",
                        detail=f"{annotations} annotation(s) present; they can carry hidden text.",
                        risk="warning",
                    )
                )
            if links:
                findings.append(
                    HiddenContentFinding(
                        kind="links",
                        detail=f"{links} hyperlink(s) present; URLs may embed identifiers.",
                        risk="info",
                    )
                )
            if widgets:
                findings.append(
                    HiddenContentFinding(
                        kind="form_fields",
                        detail=f"{widgets} form field(s) present; values may not be redacted as text.",
                        risk="high",
                    )
                )
            attachments = list(doc.embfile_names() or [])
            if attachments:
                findings.append(
                    HiddenContentFinding(
                        kind="attachments",
                        detail=f"{len(attachments)} embedded file(s) attached to the PDF.",
                        risk="high",
                    )
                )
            if images:
                findings.append(
                    HiddenContentFinding(
                        kind="embedded_images",
                        detail=f"{images} embedded image(s); text inside images requires OCR.",
                        risk="info",
                    )
                )
            try:
                layers = doc.get_layers()  # type: ignore[attr-defined]
                if layers:
                    findings.append(
                        HiddenContentFinding(
                            kind="optional_content_layers",
                            detail=f"{len(layers)} optional content layer(s) present.",
                            risk="warning",
                        )
                    )
            except Exception:
                pass
            try:
                names = doc.xref_get_key(doc.pdf_catalog(), "Names/JavaScript")
                if names and names[0] != "null":
                    findings.append(
                        HiddenContentFinding(
                            kind="javascript",
                            detail="Document-level JavaScript is present.",
                            risk="high",
                        )
                    )
            except Exception:
                pass
        return findings

    def redact_regions(
        self,
        source: Path,
        destination: Path,
        regions: list[tuple[int, tuple[float, float, float, float]]],
        style: RedactionStyle = RedactionStyle.BLACK_BOX,
    ) -> RedactionOutcome:
        outcome = RedactionOutcome()
        with pymupdf.open(source) as doc:
            for page_no, bbox in regions:
                if not 1 <= page_no <= len(doc):
                    outcome.warnings.append(f"Region page {page_no} does not exist.")
                    continue
                page = doc[page_no - 1]
                page.add_redact_annot(pymupdf.Rect(bbox), fill=self._fill(style))
                page.apply_redactions(
                    images=pymupdf.PDF_REDACT_IMAGE_NONE,
                    graphics=pymupdf.PDF_REDACT_LINE_ART_NONE,
                )
                outcome.operations.append(
                    RedactionOperation(
                        detection_id=f"region-{page_no}-{bbox[0]}",
                        entity_type="MANUAL_REGION",
                        page=page_no,
                        applied=True,
                        mechanism="pdf_manual_region",
                    )
                )
            self._sanitize_metadata(doc, outcome)
            doc.save(destination, garbage=4, deflate=True, clean=True)
        return outcome
