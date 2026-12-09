"""Raster image sanitization (PNG, JPEG, TIFF, BMP, WebP)."""

from __future__ import annotations

from pathlib import Path

from PIL import ExifTags, Image, ImageDraw, ImageFilter, ImageFont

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
    RedactionItem,
    RedactionOutcome,
)
from maskmydocs.processors.ocr import get_engine, preprocess_image

Image.MAX_IMAGE_PIXELS = 250_000_000

_SENSITIVE_EXIF = {
    "GPSInfo",
    "Make",
    "Model",
    "Artist",
    "Copyright",
    "ImageDescription",
    "UserComment",
    "Software",
    "DateTime",
    "DateTimeOriginal",
}

_FORMAT_MAP = {
    ".png": "PNG",
    ".jpg": "JPEG",
    ".jpeg": "JPEG",
    ".tif": "TIFF",
    ".tiff": "TIFF",
    ".bmp": "BMP",
    ".webp": "WEBP",
}


class ImageProcessor(DocumentProcessor):
    """Handles single-page raster images, with optional OCR."""

    format = "image"
    extensions = set(_FORMAT_MAP)

    def supports_ocr(self) -> bool:
        return True

    def validate(self, source: Path) -> list[str]:
        super().validate(source)
        try:
            with Image.open(source) as image:
                image.verify()
        except Exception as exc:
            raise DocumentError(f"{source.name} is not a readable image: {exc}") from exc
        return []

    def page_count(self, source: Path) -> int:
        return 1

    def extract(self, source: Path) -> ExtractedDocument:
        self.validate(source)
        units: list[TextUnit] = []
        warnings: list[str] = []
        ocr_used = False
        ocr_quality: dict[str, float] = {}
        text_source = "none"

        with Image.open(source) as image:
            if self.options.ocr:
                engine = get_engine(self.options.ocr_engine)
                if engine.available():
                    language = self.options.ocr_languages[0]
                    result = engine.run(preprocess_image(image), language=language)
                    ocr_used = bool(result.text.strip())
                    if ocr_used:
                        text_source = "ocr"
                    ocr_quality[1] = round(result.mean_confidence, 1)
                    warnings.extend(result.warnings)
                    for line in result.lines:
                        if not line.text.strip():
                            continue
                        words = [
                            {
                                "text": word.text,
                                "start": word.start,
                                "end": word.end,
                                "bbox": word.bbox,
                            }
                            for word in line.words
                        ]
                        units.append(
                            TextUnit(
                                index=len(units),
                                page=1,
                                text=line.text,
                                bbox=line.bbox,
                                locator={"kind": "ocr_line", "words": words},
                            )
                        )
                else:
                    warnings.append(
                        "OCR is unavailable, so no text could be extracted from this image. "
                        "Install Tesseract to scan images, or use manual region redaction."
                    )
            else:
                warnings.append(
                    "No text layer in a raster image: enable OCR to detect text, "
                    "or use manual redaction regions."
                )

        return ExtractedDocument(
            path=source,
            format="image",
            page_count=1,
            units=units,
            text_source=text_source,
            has_selectable_text=False,
            ocr_used=ocr_used,
            warnings=warnings,
            ocr_quality=ocr_quality,
        )

    def redact(
        self,
        source: Path,
        destination: Path,
        items: list[RedactionItem],
        style: RedactionStyle,
    ) -> RedactionOutcome:
        outcome = RedactionOutcome()
        extension = destination.suffix.lower()
        save_format = _FORMAT_MAP.get(extension) or _FORMAT_MAP.get(source.suffix.lower(), "PNG")

        with Image.open(source) as opened:
            image = opened.convert("RGBA" if save_format in {"PNG", "WEBP"} else "RGB")
            has_alpha_source = "A" in opened.mode or "transparency" in opened.info
            for item in items:
                if item.detection.bbox is None:
                    # Locate the value using a fresh OCR pass when no coordinates are known.
                    if not self.options.ocr:
                        outcome.operations.append(
                            RedactionOperation(
                                detection_id=item.detection.id,
                                entity_type=item.detection.entity_type.value,
                                page=1,
                                applied=False,
                                mechanism="image_redaction",
                                note="no bounding box available for this detection",
                            )
                        )
                        continue
                    outcome.warnings.append(
                        "A detection without coordinates was skipped; redact images after "
                        "an OCR scan so bounding boxes are available."
                    )
                    continue
                self._paint(image, item, style)
                outcome.operations.append(
                    RedactionOperation(
                        detection_id=item.detection.id,
                        entity_type=item.detection.entity_type.value,
                        page=1,
                        applied=True,
                        mechanism=f"image_{style.value}",
                    )
                )

            if style == RedactionStyle.BLACK_BOX and has_alpha_source and save_format == "PNG":
                pass
            # Saving without the original info dict strips EXIF/ICC/text chunks.
            destination.parent.mkdir(parents=True, exist_ok=True)
            save_kwargs: dict = {}
            if save_format == "JPEG":
                image = image.convert("RGB")
                save_kwargs = {"quality": 92, "optimize": True}
            elif save_format in {"PNG", "WEBP"}:
                save_kwargs = {"optimize": True}
            image.save(destination, format=save_format, **save_kwargs)

        outcome.metadata_sanitized = True
        outcome.hidden_content_handled.append("exif")
        note = self._occlusion_style_note(style)
        if note:
            outcome.warnings.append(note)
        return outcome

    def _paint(self, image: Image.Image, item: RedactionItem, style: RedactionStyle) -> None:
        box = tuple(int(round(value)) for value in item.detection.bbox)  # type: ignore[arg-type]
        draw = ImageDraw.Draw(image)
        if style in {RedactionStyle.BLACK_BOX, RedactionStyle.REMOVE}:
            colour = (0, 0, 0, 255) if style == RedactionStyle.BLACK_BOX else (255, 255, 255, 255)
            draw.rectangle(box, fill=colour)
        elif style == RedactionStyle.BLUR:
            region = image.crop(box).filter(ImageFilter.GaussianBlur(radius=12))
            image.paste(region, box)
        elif style == RedactionStyle.PIXELATE:
            region = image.crop(box)
            small = region.resize(
                (max(1, region.width // 10), max(1, region.height // 10)),
                Image.Resampling.BILINEAR,
            )
            image.paste(small.resize(region.size, Image.Resampling.NEAREST), box)
        else:
            draw.rectangle(box, fill=(255, 255, 255, 255))
            if item.replacement:
                font = self._font(max(10, int((box[3] - box[1]) * 0.7)))
                draw.text((box[0] + 2, box[1] + 1), item.replacement, fill=(0, 0, 0, 255), font=font)

    @staticmethod
    def _font(size: int):
        try:
            return ImageFont.load_default(size=size)
        except Exception:
            return ImageFont.load_default()

    def redact_regions(
        self,
        source: Path,
        destination: Path,
        regions: list[tuple[int, tuple[float, float, float, float]]],
        style: RedactionStyle = RedactionStyle.BLACK_BOX,
    ) -> RedactionOutcome:
        outcome = RedactionOutcome()
        with Image.open(source) as opened:
            image = opened.convert("RGB")
            draw = ImageDraw.Draw(image)
            for _, bbox in regions:
                box = tuple(int(round(value)) for value in bbox)
                if style == RedactionStyle.REMOVE:
                    draw.rectangle(box, fill=(255, 255, 255))
                else:
                    draw.rectangle(box, fill=(0, 0, 0))
                outcome.operations.append(
                    RedactionOperation(
                        detection_id=f"region-{box[0]}-{box[1]}",
                        entity_type="MANUAL_REGION",
                        page=1,
                        applied=True,
                        mechanism="image_manual_region",
                    )
                )
            save_format = _FORMAT_MAP.get(destination.suffix.lower(), "PNG")
            image.save(destination, format=save_format, quality=92) if save_format == "JPEG" else image.save(
                destination, format=save_format
            )
        outcome.metadata_sanitized = True
        return outcome

    def read_metadata(self, source: Path) -> DocumentMetadata:
        fields: dict[str, str] = {}
        with Image.open(source) as image:
            for key, value in (image.info or {}).items():
                if isinstance(value, (str, int, float)):
                    fields[str(key)] = str(value)
            try:
                exif = image.getexif()
                for tag_id, value in exif.items():
                    tag = ExifTags.TAGS.get(tag_id, str(tag_id))
                    if isinstance(value, bytes):
                        continue
                    fields[f"exif:{tag}"] = str(value)
                gps = exif.get_ifd(ExifTags.IFD.GPSInfo) if hasattr(exif, "get_ifd") else {}
                if gps:
                    fields["exif:GPSInfo"] = f"{len(gps)} GPS tag(s)"
            except Exception:
                fields["exif"] = "unreadable"
        return DocumentMetadata(fields=fields)

    def inspect_hidden(self, source: Path) -> list[HiddenContentFinding]:
        findings: list[HiddenContentFinding] = []
        with Image.open(source) as image:
            info = image.info or {}
            if "exif" in info:
                findings.append(
                    HiddenContentFinding(
                        kind="exif",
                        detail="EXIF metadata present (may include device, author and GPS data).",
                        risk="high",
                    )
                )
            if "comment" in info:
                findings.append(
                    HiddenContentFinding(
                        kind="image_comment",
                        detail="Image comment field present.",
                        risk="warning",
                    )
                )
            if image.format in {"PNG", "TIFF"} and info.get("text"):
                findings.append(
                    HiddenContentFinding(
                        kind="png_text_chunk",
                        detail="PNG text chunk present.",
                        risk="warning",
                    )
                )
        return findings
