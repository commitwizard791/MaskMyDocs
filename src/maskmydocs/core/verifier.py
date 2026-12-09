"""Post-export verification of sanitized documents."""

from __future__ import annotations

import re
from pathlib import Path

from maskmydocs.core.info import build_document_info
from maskmydocs.errors import VerificationError
from maskmydocs.models.entities import Detection
from maskmydocs.models.results import VerificationCheck, VerificationReport
from maskmydocs.privacy import hidden_content
from maskmydocs.privacy import metadata as metadata_privacy
from maskmydocs.processors import get_processor
from maskmydocs.processors.base import ProcessorOptions

_AGGREGATE = {
    "passed": 0,
    "manual_review": 1,
    "unsupported": 2,
    "incomplete": 3,
    "failed": 4,
}


def _normalize_text(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip().casefold()


def _digits(value: str) -> str:
    return re.sub(r"\D", "", value)


def _contains(haystack: str, needle: str) -> bool:
    if not needle or len(needle) < 4:
        return False
    if needle in haystack:
        return True
    normalized = _normalize_text(haystack)
    if _normalize_text(needle) in normalized:
        return True
    digits = _digits(needle)
    if len(digits) >= 8 and len(digits) == len(needle) - needle.count(" ") - needle.count("-"):
        return digits in _digits(haystack)
    return False


def verify_output(
    output_path: str | Path,
    *,
    source_path: str | Path | None = None,
    detections: list[Detection] | None = None,
    source_text_source: str | None = None,
    source_ocr_used: bool = False,
    source_page_count: int | None = None,
    source_has_text: bool = True,
) -> VerificationReport:
    """Re-open an exported document and check that redactions held.

    Checks are deliberately conservative: when a check cannot be completed it is
    reported as incomplete or manual_review, never as passed.
    """
    output = Path(output_path)
    if not output.exists():
        raise VerificationError(f"Output document not found: {output}")

    options = ProcessorOptions(ocr=True, ocr_engine="auto")
    processor = get_processor(output, options)
    try:
        extraction = processor.extract(output)
    except Exception as exc:
        raise VerificationError(f"Could not re-open {output.name} for verification: {exc}") from exc

    document = build_document_info(output, processor, extraction)
    checks: list[VerificationCheck] = []
    unsupported: list[str] = []
    warnings: list[str] = list(extraction.warnings)
    residual = 0

    checks.append(
        VerificationCheck(
            name="output_readable",
            status="passed",
            detail="The exported document could be re-opened and parsed.",
        )
    )

    if output.suffix.lower() in {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".webp"} and not extraction.ocr_used:
        checks.append(
            VerificationCheck(
                name="residual_values",
                status="unsupported",
                detail=(
                    "This format has no text layer and OCR was unavailable, so text "
                    "removal could not be verified. Perform a visual review."
                ),
            )
        )
        unsupported.append("image_text_verification")
    elif detections is not None:
        output_text = extraction.text
        residual_detections = [
            detection
            for detection in detections
            if _contains(output_text, detection.value)
        ]
        residual = len(residual_detections)
        if residual_detections:
            checks.append(
                VerificationCheck(
                    name="residual_values",
                    status="failed",
                    detail=(
                        f"{residual} previously detected value(s) still appear in the "
                        "output text layer."
                    ),
                )
            )
        elif extraction.ocr_used:
            checks.append(
                VerificationCheck(
                    name="residual_values",
                    status="manual_review",
                    detail=(
                        "No original values were found by re-OCR, but OCR is approximate. "
                        "Visually confirm the redactions."
                    ),
                )
            )
        else:
            checks.append(
                VerificationCheck(
                    name="residual_values",
                    status="passed",
                    detail="None of the redacted values were found in the output text.",
                )
            )
    else:
        checks.append(
            VerificationCheck(
                name="residual_values",
                status="incomplete",
                detail=(
                    "No source document was supplied, so removal of specific values "
                    "could not be checked."
                ),
            )
        )

    metadata_report = metadata_privacy.inspect_document(processor, output)
    risky_metadata = metadata_privacy.risky_entries(metadata_report)
    if not metadata_report.inspected:
        checks.append(
            VerificationCheck(
                name="metadata",
                status="incomplete",
                detail="Metadata could not be inspected.",
            )
        )
    elif risky_metadata:
        keys = ", ".join(entry.key for entry in risky_metadata)
        checks.append(
            VerificationCheck(
                name="metadata",
                status="failed",
                detail=f"Output still exposes metadata fields: {keys}.",
            )
        )
    else:
        checks.append(
            VerificationCheck(
                name="metadata",
                status="passed",
                detail="No medium/high-risk metadata fields remain.",
            )
        )

    hidden = hidden_content.inspect(processor, output)
    high_hidden = [item for item in hidden if item.risk == "high"]
    notable_hidden = [item for item in hidden if item.risk == "warning"]
    if high_hidden:
        checks.append(
            VerificationCheck(
                name="hidden_content",
                status="failed",
                detail=(
                    f"{len(high_hidden)} high-risk hidden-content finding(s): "
                    + ", ".join(sorted({item.kind for item in high_hidden}))
                ),
            )
        )
    elif notable_hidden:
        checks.append(
            VerificationCheck(
                name="hidden_content",
                status="manual_review",
                detail=(
                    f"{len(notable_hidden)} hidden-content finding(s) need review: "
                    + ", ".join(sorted({item.kind for item in notable_hidden}))
                ),
            )
        )
    else:
        checks.append(
            VerificationCheck(
                name="hidden_content",
                status="passed",
                detail="No hidden content found in the output.",
            )
        )

    if source_page_count is not None:
        if document.page_count != source_page_count:
            checks.append(
                VerificationCheck(
                    name="page_structure",
                    status="failed",
                    detail=(
                        f"Page count changed from {source_page_count} to {document.page_count}."
                    ),
                )
            )
        else:
            checks.append(
                VerificationCheck(
                    name="page_structure",
                    status="passed",
                    detail=f"{document.page_count} page(s) preserved.",
                )
            )

    output_has_text = bool(extraction.text.strip())
    if not output_has_text:
        checks.append(
            VerificationCheck(
                name="text_layer",
                status="manual_review",
                detail=(
                    "The output has no extractable text (image-only or rasterised pages); "
                    "only a visual review can confirm the result."
                ),
            )
        )
    elif source_text_source in {"ocr", "mixed"} and not source_has_text:
        checks.append(
            VerificationCheck(
                name="text_layer",
                status="passed",
                detail="Output text layer is readable.",
            )
        )
    else:
        checks.append(
            VerificationCheck(
                name="text_layer",
                status="passed",
                detail="Output retains an extractable text layer.",
            )
        )

    if source_ocr_used:
        warnings.append(
            "The source required OCR. Text-based verification cannot guarantee that "
            "image pixels were sanitized; a visual check is required."
        )

    status = max((check.status for check in checks), key=lambda item: _AGGREGATE.get(item, 3))
    manual_review = status != "passed" or bool(source_ocr_used)
    return VerificationReport(
        document=document,
        source_document=Path(source_path).name if source_path else None,
        checks=checks,
        status=status,
        manual_review_required=manual_review,
        residual_entities=residual,
        unsupported=unsupported,
        warnings=warnings,
    )
