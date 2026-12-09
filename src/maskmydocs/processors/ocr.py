"""OCR backend abstraction with Tesseract support and preprocessing."""

from __future__ import annotations

import io
import os
import shutil
import sys
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from PIL import Image, ImageFilter, ImageOps

from maskmydocs.errors import OcrUnavailableError
from maskmydocs.models.document import TextUnit


@dataclass
class OcrWord:
    text: str
    start: int
    end: int
    bbox: tuple[float, float, float, float]
    confidence: float = 0.0


@dataclass
class OcrLine:
    text: str
    bbox: tuple[float, float, float, float]
    words: list[OcrWord] = field(default_factory=list)


@dataclass
class OcrResult:
    text: str
    lines: list[OcrLine]
    engine: str
    language: str
    mean_confidence: float = 0.0
    warnings: list[str] = field(default_factory=list)


TESSERACT_ENV_VAR = "MASKMYDOCS_TESSERACT"

TESSERACT_INSTALL_HINT = (
    'Install the Python part with: pip install "maskmydocs[ocr]". '
    "Install the Tesseract program from https://github.com/tesseract-ocr/tesseract "
    "(Windows: winget install --id UB-Mannheim.TesseractOCR -e). "
    f"If it is installed in an unusual folder, set {TESSERACT_ENV_VAR} to the full path "
    "of the tesseract executable."
)


def tesseract_candidate_paths(
    platform: str | None = None, env: Mapping[str, str] | None = None
) -> list[Path]:
    """Standard install locations of the tesseract executable for a platform."""
    platform = platform or sys.platform
    env = os.environ if env is None else env
    if platform.startswith("win"):
        roots = [
            env.get("ProgramFiles"),
            env.get("ProgramW6432"),
            env.get("ProgramFiles(x86)"),
            r"C:\Program Files",
            r"C:\Program Files (x86)",
        ]
        local = env.get("LOCALAPPDATA")
        if local:
            roots.append(str(Path(local) / "Programs"))
        paths = [Path(root) / "Tesseract-OCR" / "tesseract.exe" for root in roots if root]
        profile = env.get("USERPROFILE")
        if profile:  # Scoop
            paths.append(Path(profile) / "scoop" / "shims" / "tesseract.exe")
    elif platform == "darwin":
        paths = [
            Path("/opt/homebrew/bin/tesseract"),
            Path("/usr/local/bin/tesseract"),
            Path("/opt/local/bin/tesseract"),
        ]
    else:
        paths = [Path("/usr/bin/tesseract"), Path("/usr/local/bin/tesseract")]

    unique: list[Path] = []
    for path in paths:
        if path not in unique:
            unique.append(path)
    return unique


def find_tesseract() -> str | None:
    """Locate the tesseract executable.

    Checks, in order: the ``MASKMYDOCS_TESSERACT`` environment variable, ``PATH``,
    then the standard install folders (e.g. ``C:\\Program Files\\Tesseract-OCR`` on
    Windows, Homebrew on macOS).
    """
    override = os.environ.get(TESSERACT_ENV_VAR, "").strip().strip('"')
    if override and Path(override).is_file():
        return override
    on_path = shutil.which("tesseract")
    if on_path:
        return on_path
    for candidate in tesseract_candidate_paths():
        if candidate.is_file():
            return str(candidate)
    return None


def _configure_pytesseract(pytesseract: Any) -> None:
    """Point pytesseract at the tesseract executable when it is not on PATH."""
    current = getattr(pytesseract.pytesseract, "tesseract_cmd", "tesseract")
    if current not in ("tesseract", "tesseract.exe") and Path(current).is_file():
        return  # explicitly configured by the caller
    found = find_tesseract()
    if found:
        pytesseract.pytesseract.tesseract_cmd = found


def tesseract_available() -> bool:
    """True when pytesseract and a tesseract binary are both usable."""
    try:
        import pytesseract

        _configure_pytesseract(pytesseract)
        pytesseract.get_tesseract_version()
        return True
    except Exception:
        return False


def available_engines() -> list[str]:
    engines = ["none"]
    if tesseract_available():
        engines.append("tesseract")
    return engines


class OcrEngine:
    name = "none"

    def available(self) -> bool:  # pragma: no cover - interface
        return False

    def run(self, image: Image.Image, language: str = "eng") -> OcrResult:  # pragma: no cover
        raise OcrUnavailableError(
            "No OCR backend is available. "
            + TESSERACT_INSTALL_HINT
            + " Documents with selectable text do not need OCR."
        )


class TesseractEngine(OcrEngine):
    name = "tesseract"

    def available(self) -> bool:
        return tesseract_available()

    def run(self, image: Image.Image, language: str = "eng") -> OcrResult:
        if not self.available():
            raise OcrUnavailableError(
                "pytesseract/Tesseract is not installed; OCR is unavailable. "
                + TESSERACT_INSTALL_HINT
            )
        import pytesseract
        from pytesseract import Output

        data: dict[str, Any] = pytesseract.image_to_data(
            image, lang=language, output_type=Output.DICT
        )
        return _result_from_tesseract(data, language)


def _result_from_tesseract(data: dict[str, Any], language: str) -> OcrResult:
    lines: dict[tuple[int, int, int], dict[str, Any]] = {}
    confidences: list[float] = []

    for index, raw_text in enumerate(data.get("text", [])):
        word = (raw_text or "").strip()
        if not word:
            continue
        try:
            confidence = float(data["conf"][index])
        except (KeyError, TypeError, ValueError):
            confidence = 0.0
        if confidence < 0:
            continue
        key = (
            int(data["block_num"][index]),
            int(data["par_num"][index]),
            int(data["line_num"][index]),
        )
        left = float(data["left"][index])
        top = float(data["top"][index])
        width = float(data["width"][index])
        height = float(data["height"][index])
        bbox = (left, top, left + width, top + height)

        entry = lines.setdefault(key, {"words": [], "conf": []})
        entry["words"].append((word, bbox, confidence))
        entry["conf"].append(confidence)
        confidences.append(confidence)

    ocr_lines: list[OcrLine] = []
    offset = 0
    text_parts: list[str] = []
    for key in sorted(lines):
        words: list[OcrWord] = []
        pieces: list[str] = []
        for word, bbox, confidence in lines[key]["words"]:
            if pieces:
                offset += 1  # single space between words
            start = offset
            pieces.append(word)
            offset += len(word)
            words.append(
                OcrWord(text=word, start=start, end=offset, bbox=bbox, confidence=confidence)
            )
        line_text = " ".join(pieces)
        x0 = min(word.bbox[0] for word in words)
        y0 = min(word.bbox[1] for word in words)
        x1 = max(word.bbox[2] for word in words)
        y1 = max(word.bbox[3] for word in words)
        ocr_lines.append(OcrLine(text=line_text, bbox=(x0, y0, x1, y1), words=words))
        text_parts.append(line_text)
        offset += 1  # newline

    mean_confidence = sum(confidences) / len(confidences) if confidences else 0.0
    result = OcrResult(
        text="\n".join(text_parts),
        lines=ocr_lines,
        engine="tesseract",
        language=language,
        mean_confidence=mean_confidence,
    )
    if mean_confidence and mean_confidence < 60:
        result.warnings.append(
            f"Low OCR confidence ({mean_confidence:.0f}/100); manual review is required."
        )
    if not ocr_lines:
        result.warnings.append("OCR produced no text; the document may be blank or unreadable.")
    return result


def bbox_for_span(unit: TextUnit, start: int | None, end: int | None) -> tuple[float, float, float, float] | None:
    """Union of OCR word boxes covering a character span within a line unit."""
    if start is None or end is None:
        return unit.bbox
    words = (unit.locator or {}).get("words") or []
    boxes = [
        word["bbox"]
        for word in words
        if word.get("start", 0) < end and word.get("end", 0) > start
    ]
    boxes = [box for box in boxes if box]
    if not boxes:
        return unit.bbox
    return (
        min(box[0] for box in boxes),
        min(box[1] for box in boxes),
        max(box[2] for box in boxes),
        max(box[3] for box in boxes),
    )


def preprocess_image(image: Image.Image, *, upscale: bool = True) -> Image.Image:
    """Basic, dependency-free preprocessing: grayscale, contrast, mild sharpen."""
    processed = ImageOps.exif_transpose(image).convert("L")
    processed = ImageOps.autocontrast(processed, cutoff=1)
    if upscale and min(processed.size) < 1000:
        scale = min(2.0, 1200 / max(1, min(processed.size)))
        processed = processed.resize(
            (int(processed.width * scale), int(processed.height * scale)),
            Image.Resampling.LANCZOS,
        )
    return processed.filter(ImageFilter.SHARPEN)


def pil_from_bytes(data: bytes) -> Image.Image:
    return Image.open(io.BytesIO(data))


def get_engine(name: str = "auto") -> OcrEngine:
    """Resolve an OCR engine; ``auto`` falls back to the null engine."""
    if name in {"auto", "tesseract"} and tesseract_available():
        return TesseractEngine()
    if name in {"none", "auto"}:
        return OcrEngine()
    raise OcrUnavailableError(
        f"OCR engine {name!r} is not available. Available: {', '.join(available_engines())}"
    )


def tesseract_languages() -> list[str]:
    try:
        import pytesseract

        _configure_pytesseract(pytesseract)
        return list(pytesseract.get_languages(config=""))
    except Exception:
        return []


def binary_present() -> bool:
    return find_tesseract() is not None
