"""Optional Microsoft Presidio adapter (local analyzer, no cloud calls)."""

from __future__ import annotations

from maskmydocs.detectors.base import BaseDetector, DetectionBuilder
from maskmydocs.errors import DetectionError
from maskmydocs.models.document import TextUnit
from maskmydocs.models.entities import Confidence, EntityType

_PRESIDIO_MAP: dict[str, EntityType] = {
    "PERSON": EntityType.PERSON,
    "EMAIL_ADDRESS": EntityType.EMAIL,
    "PHONE_NUMBER": EntityType.PHONE,
    "LOCATION": EntityType.ADDRESS,
    "CREDIT_CARD": EntityType.CREDIT_CARD,
    "IBAN_CODE": EntityType.IBAN,
    "IP_ADDRESS": EntityType.IP_ADDRESS,
    "URL": EntityType.URL,
    "US_SSN": EntityType.SSN,
    "DATE_TIME": EntityType.DATE_OF_BIRTH,
    "NRP": EntityType.PERSON,
    "ORGANIZATION": EntityType.ORGANIZATION,
}


def presidio_available() -> bool:
    try:
        import presidio_analyzer  # noqa: F401

        return True
    except Exception:
        return False


class PresidioDetector(BaseDetector):
    """Runs Presidio's analyzer locally and maps results onto MaskMyDocs entities."""

    name = "presidio"
    method = "presidio"
    entities = set(_PRESIDIO_MAP.values())

    def __init__(self, languages: list[str] | None = None) -> None:
        try:
            from presidio_analyzer import AnalyzerEngine
        except ImportError as exc:  # pragma: no cover - optional dependency
            raise DetectionError(
                'Presidio is not installed. Install with pip install "maskmydocs[presidio]"'
            ) from exc
        self._languages = languages or ["en"]
        try:
            self._engine = AnalyzerEngine()
        except Exception as exc:  # pragma: no cover - model-dependent
            raise DetectionError(f"Presidio could not initialise a local analyzer: {exc}") from exc

    def analyze(self, unit: TextUnit, *, builder: DetectionBuilder) -> list:
        results = self._engine.analyze(text=unit.text, language=self._languages[0])
        found = []
        for result in results:
            mapped = _PRESIDIO_MAP.get(result.entity_type)
            if mapped is None:
                continue
            value = unit.text[result.start : result.end]
            if not value.strip():
                continue
            if result.score >= 0.75:
                confidence = Confidence.HIGH
            elif result.score >= 0.45:
                confidence = Confidence.MEDIUM
            else:
                confidence = Confidence.LOW
            found.append(
                builder.make(
                    unit,
                    mapped,
                    value,
                    result.start,
                    result.end,
                    rule=f"presidio:{result.entity_type}",
                    confidence=confidence,
                    review_required=confidence != Confidence.HIGH,
                    method="presidio",
                )
            )
        return found
