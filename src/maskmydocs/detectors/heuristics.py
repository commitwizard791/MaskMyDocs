"""Heuristic detectors for names, addresses and organizations.

These are deliberately conservative. They exist to surface review candidates,
not to give authoritative answers; a validated NER backend (spaCy/Presidio)
can be layered on top when installed.
"""

from __future__ import annotations

import re

from maskmydocs.detectors.base import BaseDetector, DetectionBuilder
from maskmydocs.models.document import TextUnit
from maskmydocs.models.entities import Confidence, EntityType

# Names never span a line break; allowing \s+ caused "Name: Rahul Sharma\nAddress"
# to be returned as one person.
_LATIN_NAME = r"[A-Z][A-Za-z'’-]+(?:[ \t]+[A-Z][A-Za-z'’-]+){0,3}"
_DEVANAGARI_NAME = r"[\u0900-\u097F]+(?:[ \t]+[\u0900-\u097F]+){0,3}"

HONORIFIC_RE = re.compile(
    rf"(?:(?:Mr|Mrs|Ms|Dr|Prof|Shri|Shree|Smt|Sushri|Er)\.?[ \t]+)({_LATIN_NAME})"
)
LABEL_NAME_RE = re.compile(
    rf"(?:^|[|;\n])\s*(?:Full\s+Name|Name|Candidate\s+Name|Employee\s+Name|"
    rf"Patient\s+Name|Customer\s+Name|Student\s+Name|Father'?s?\s+Name|Mother'?s?\s+Name)"
    rf"\s*[:\-]\s*({_LATIN_NAME}|{_DEVANAGARI_NAME})",
    re.MULTILINE,
)
PDF_LABEL_NAME_RE = re.compile(
    rf"(?:Full\s+Name|Name|Candidate\s+Name|Employee\s+Name|Patient\s+Name|"
    rf"Customer\s+Name|Student\s+Name)\s*[:\-]\s*({_LATIN_NAME}|{_DEVANAGARI_NAME})"
)

ADDRESS_KEYWORDS = (
    "road", "street", "lane", "nagar", "colony", "sector", "apartment", "apt",
    "flat", "floor", "block", "village", "taluka", "tehsil", "district", "po",
    "post", "house", "plot", "cross", "layout", "extension", "marg", "chowk",
    "society", "complex", "residency", "enclave", "phase",
)

ORG_SUFFIX_RE = re.compile(
    r"(?<![\w])([A-Z][\w&.,'()-]*(?:\s+[A-Z][\w&.,'()-]*){0,4}\s+"
    r"(?:Pvt\.?\s+Ltd\.?|Private\s+Limited|Limited|Ltd\.?|LLP|Inc\.?|Corp\.?|"
    r"Technologies|Solutions|Systems|Bank|Hospital|University|Institute|"
    r"Laboratories|Consulting|Enterprises)(?![\w]))"
)


class HeuristicDetector(BaseDetector):
    name = "heuristics"
    method = "heuristic"
    entities = {EntityType.PERSON, EntityType.ADDRESS, EntityType.ORGANIZATION}

    def analyze(self, unit: TextUnit, *, builder: DetectionBuilder) -> list:
        text = unit.text
        found = []

        for match in HONORIFIC_RE.finditer(text):
            found.append(
                builder.make(
                    unit,
                    EntityType.PERSON,
                    match.group(1),
                    match.start(1),
                    match.end(1),
                    rule="honorific_prefix",
                    confidence=Confidence.MEDIUM,
                    review_required=True,
                    method="heuristic",
                )
            )

        for regex, rule in ((LABEL_NAME_RE, "name_label"), (PDF_LABEL_NAME_RE, "name_label")):
            for match in regex.finditer(text):
                value = match.group(1).strip().rstrip(",;:")
                if len(value) < 3 or value.lower() in {"name", "full name"}:
                    continue
                found.append(
                    builder.make(
                        unit,
                        EntityType.PERSON,
                        value,
                        match.start(1),
                        match.start(1) + len(value),
                        rule=rule,
                        confidence=Confidence.MEDIUM,
                        review_required=True,
                        method="heuristic",
                    )
                )

        for line_match in re.finditer(r"[^\n]{12,200}", text):
            line = line_match.group(0).strip()
            lowered = line.lower()
            if not re.search(r"\d", line):
                continue
            if not any(keyword in lowered for keyword in ADDRESS_KEYWORDS):
                continue
            # Skip lines that are mostly a table row of numbers.
            if sum(char.isalpha() for char in line) < 8:
                continue
            found.append(
                builder.make(
                    unit,
                    EntityType.ADDRESS,
                    line,
                    line_match.start(0),
                    line_match.start(0) + len(line),
                    rule="address_keywords",
                    confidence=Confidence.LOW,
                    review_required=True,
                    method="heuristic",
                )
            )

        for match in ORG_SUFFIX_RE.finditer(text):
            value = match.group(1).strip()
            found.append(
                builder.make(
                    unit,
                    EntityType.ORGANIZATION,
                    value,
                    match.start(1),
                    match.end(1),
                    rule="organization_suffix",
                    confidence=Confidence.LOW,
                    review_required=True,
                    method="heuristic",
                )
            )

        return found
