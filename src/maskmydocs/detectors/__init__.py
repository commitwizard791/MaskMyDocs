"""Detection engine: regex, India pack, heuristics, custom rules and plugins."""

from maskmydocs.detectors.base import BaseDetector, DetectionBuilder
from maskmydocs.detectors.contextual import adjust, dedupe
from maskmydocs.detectors.custom import CustomDetector, CustomRule, load_rule_dirs, load_rules
from maskmydocs.detectors.india import IndiaDetector
from maskmydocs.detectors.regex import RegexDetector
from maskmydocs.detectors.registry import DetectorBundle, build_detectors

__all__ = [
    "BaseDetector",
    "CustomDetector",
    "CustomRule",
    "DetectionBuilder",
    "DetectorBundle",
    "IndiaDetector",
    "RegexDetector",
    "adjust",
    "build_detectors",
    "dedupe",
    "load_rule_dirs",
    "load_rules",
]
