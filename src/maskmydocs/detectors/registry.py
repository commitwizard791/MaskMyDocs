"""Detector registry used by the scanner."""

from __future__ import annotations

from dataclasses import dataclass, field

from maskmydocs.detectors.base import BaseDetector
from maskmydocs.detectors.contextual import ContextualDetector
from maskmydocs.detectors.custom import CustomDetector, CustomRule
from maskmydocs.detectors.heuristics import HeuristicDetector
from maskmydocs.detectors.india import IndiaDetector
from maskmydocs.detectors.regex import RegexDetector


@dataclass
class DetectorBundle:
    detectors: list[BaseDetector] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def build_detectors(
    *,
    custom_rules: list[CustomRule] | None = None,
    enable_heuristics: bool = True,
    enable_india: bool = True,
    enable_ner: bool = False,
    ner_model: str = "en_core_web_sm",
    enable_presidio: bool = False,
    extra_detectors: list[BaseDetector] | None = None,
) -> DetectorBundle:
    """Assemble the detector chain.

    Optional backends that are requested but unavailable produce warnings rather
    than silent degradation.
    """
    bundle = DetectorBundle()
    bundle.detectors.append(RegexDetector())
    if enable_india:
        bundle.detectors.append(IndiaDetector())
    if enable_heuristics:
        bundle.detectors.append(HeuristicDetector())
    bundle.detectors.append(ContextualDetector())

    if enable_ner:
        from maskmydocs.detectors.ner import SpaCyDetector, spacy_available

        model = ner_model
        if spacy_available(model):
            try:
                bundle.detectors.append(SpaCyDetector(model))
            except Exception as exc:  # pragma: no cover - environment dependent
                bundle.warnings.append(f"spaCy detector disabled: {exc}")
        else:
            bundle.warnings.append(
                f"spaCy NER requested but model {model!r} is not installed; "
                "continuing without NLP detection."
            )

    if enable_presidio:
        from maskmydocs.detectors.presidio_adapter import PresidioDetector, presidio_available

        if presidio_available():
            try:
                bundle.detectors.append(PresidioDetector())
            except Exception as exc:  # pragma: no cover - environment dependent
                bundle.warnings.append(f"Presidio detector disabled: {exc}")
        else:
            bundle.warnings.append(
                "Presidio requested but not installed; continuing without it."
            )

    if custom_rules:
        bundle.detectors.append(CustomDetector(custom_rules))

    if extra_detectors:
        bundle.detectors.extend(extra_detectors)

    return bundle
