"""Optional NLP-backed detection via spaCy (local inference only)."""

from __future__ import annotations

from maskmydocs.detectors.base import BaseDetector, DetectionBuilder
from maskmydocs.errors import DetectionError
from maskmydocs.models.document import TextUnit
from maskmydocs.models.entities import Confidence, EntityType

_SPACY_LABEL_MAP: dict[str, EntityType] = {
    "PERSON": EntityType.PERSON,
    "ORG": EntityType.ORGANIZATION,
    "GPE": EntityType.ADDRESS,
    "LOC": EntityType.ADDRESS,
    "FAC": EntityType.ADDRESS,
}


def spacy_available(model: str = "en_core_web_sm") -> bool:
    try:
        import spacy

        return spacy.util.is_package(model)
    except Exception:
        return False


class SpaCyDetector(BaseDetector):
    """Named entity recognition with a local spaCy model.

    Install with ``pip install "maskmydocs[ner]"`` plus a model, e.g.
    ``python -m spacy download en_core_web_sm``. Nothing leaves the machine.
    """

    name = "spacy_ner"
    method = "nlp"
    entities = {EntityType.PERSON, EntityType.ORGANIZATION, EntityType.ADDRESS}

    def __init__(self, model: str = "en_core_web_sm") -> None:
        try:
            import spacy
        except ImportError as exc:  # pragma: no cover - optional dependency
            raise DetectionError(
                'spaCy is not installed. Install with pip install "maskmydocs[ner]"'
            ) from exc
        try:
            self._nlp = spacy.load(model)
        except Exception as exc:  # pragma: no cover - model-dependent
            raise DetectionError(
                f"spaCy model {model!r} is unavailable. "
                f"Install it with: python -m spacy download {model}"
            ) from exc

    def analyze(self, unit: TextUnit, *, builder: DetectionBuilder) -> list:
        found = []
        doc = self._nlp(unit.text)
        for entity in doc.ents:
            mapped = _SPACY_LABEL_MAP.get(entity.label_)
            if mapped is None:
                continue
            value = entity.text.strip()
            if len(value) < 2:
                continue
            found.append(
                builder.make(
                    unit,
                    mapped,
                    value,
                    entity.start_char,
                    entity.end_char,
                    rule=f"spacy:{entity.label_}",
                    confidence=Confidence.MEDIUM,
                    review_required=True,
                    method="nlp",
                )
            )
        return found
