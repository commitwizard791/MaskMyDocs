"""Detector interfaces and shared construction helpers."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass

from maskmydocs.models.document import TextUnit
from maskmydocs.models.entities import Confidence, Detection, EntityType


@dataclass
class DetectionBuilder:
    """Creates detections with consistent unit/page/bbox bookkeeping."""

    def make(
        self,
        unit: TextUnit,
        entity_type: EntityType,
        value: str,
        start: int | None,
        end: int | None,
        *,
        rule: str,
        confidence: Confidence = Confidence.MEDIUM,
        review_required: bool = False,
        method: str = "regex",
        context: str | None = None,
        label: str | None = None,
    ) -> Detection:
        return Detection(
            entity_type=entity_type,
            value=value,
            page=unit.page,
            start=start,
            end=end,
            bbox=unit.bbox,
            method=method,
            rule=rule,
            confidence=confidence,
            review_required=review_required,
            unit=unit.index,
            context=context,
            label=label,
        )


class BaseDetector(ABC):
    """A pluggable detector working on a single text unit."""

    name: str = "detector"
    method: str = "regex"
    entities: set[EntityType] = set()

    @abstractmethod
    def analyze(self, unit: TextUnit, *, builder: DetectionBuilder) -> list[Detection]:
        """Return detections for ``unit``."""

    def analyze_all(self, units: list[TextUnit]) -> list[Detection]:
        builder = DetectionBuilder()
        detections: list[Detection] = []
        for unit in units:
            if not unit.text or not unit.text.strip():
                continue
            detections.extend(self.analyze(unit, builder=builder))
        return detections
