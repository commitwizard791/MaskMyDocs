"""Scan orchestration: extraction, detection, context, metadata, assessment."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from maskmydocs.core.info import build_document_info
from maskmydocs.detectors.base import BaseDetector
from maskmydocs.detectors.contextual import adjust, dedupe
from maskmydocs.errors import DocumentError
from maskmydocs.models.entities import (
    CONFIDENCE_ORDER,
    Confidence,
    Detection,
    EntityType,
)
from maskmydocs.models.results import ScanResult
from maskmydocs.privacy import audit, hidden_content
from maskmydocs.privacy import metadata as metadata_privacy
from maskmydocs.processors import get_processor
from maskmydocs.processors.base import ProcessorOptions
from maskmydocs.processors.ocr import bbox_for_span


@dataclass
class Scanner:
    detectors: list[BaseDetector]
    options: ProcessorOptions = field(default_factory=ProcessorOptions)
    entities: set[EntityType] | None = None
    min_confidence: Confidence = Confidence.REVIEW
    inspect_metadata: bool = True
    inspect_hidden_content: bool = True

    def scan(self, source: str | Path) -> ScanResult:
        path = Path(source)
        if not path.exists():
            raise DocumentError(f"Document not found: {path}")
        if not path.is_file():
            raise DocumentError(f"Not a file: {path}")

        processor = get_processor(path, self.options)
        extraction = processor.extract(path)
        warnings = list(extraction.warnings)

        detections: list[Detection] = []
        for detector in self.detectors:
            try:
                detections.extend(detector.analyze_all(extraction.units))
            except Exception as exc:  # one broken detector must not stop the scan
                warnings.append(f"Detector {detector.name} failed: {exc}")

        by_unit: dict[int, list[Detection]] = {}
        for detection in detections:
            by_unit.setdefault(detection.unit, []).append(detection)
        units = {unit.index: unit for unit in extraction.units}
        for unit_index, unit_detections in by_unit.items():
            unit = units.get(unit_index)
            if unit is None:
                continue
            adjust(unit_detections, unit)
            for detection in unit_detections:
                if unit.locator.get("kind") == "ocr_line" and detection.start is not None:
                    refined = bbox_for_span(unit, detection.start, detection.end)
                    if refined:
                        detection.bbox = refined

        detections = dedupe(detections)
        detections = self._filter(detections)
        detections.sort(key=lambda item: (item.page, item.unit, item.start or 0))

        metadata_report = (
            metadata_privacy.inspect_document(processor, path)
            if self.inspect_metadata
            else metadata_privacy.MetadataReport(inspected=False)
        )
        hidden = hidden_content.inspect(processor, path) if self.inspect_hidden_content else []

        assessment = audit.assess_scan(
            detections=detections,
            metadata=metadata_report,
            hidden_content=hidden,
            extraction=extraction,
            warnings=warnings,
        )

        counts: dict[str, int] = {}
        for detection in detections:
            counts[detection.entity_type.value] = counts.get(detection.entity_type.value, 0) + 1

        return ScanResult(
            document=build_document_info(path, processor, extraction),
            scan_status="completed" if extraction.text_source != "none" or not extraction.warnings else "partial",
            privacy=assessment,
            detections=detections,
            counts_by_type=counts,
            metadata=metadata_report,
            hidden_content=hidden,
            warnings=warnings,
            review_required=sum(1 for item in detections if item.review_required),
            text_source=extraction.text_source,
        )

    def _filter(self, detections: list[Detection]) -> list[Detection]:
        selected = self.entities
        threshold = CONFIDENCE_ORDER[self.min_confidence]
        return [
            detection
            for detection in detections
            if (selected is None or detection.entity_type in selected)
            and CONFIDENCE_ORDER[detection.confidence] >= threshold
        ]
