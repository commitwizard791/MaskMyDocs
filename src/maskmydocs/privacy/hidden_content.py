"""Hidden-content inspection shared by the scanner and Risk Inspector."""

from __future__ import annotations

from pathlib import Path

from maskmydocs.models.results import HiddenContentFinding
from maskmydocs.processors.base import DocumentProcessor


def inspect(processor: DocumentProcessor, path: Path) -> list[HiddenContentFinding]:
    try:
        findings = list(processor.inspect_hidden(path))
    except Exception as exc:
        return [
            HiddenContentFinding(
                kind="inspection_failed",
                detail=f"Hidden-content inspection failed: {exc}",
                risk="warning",
            )
        ]
    seen: set[tuple[str, str]] = set()
    unique: list[HiddenContentFinding] = []
    for finding in findings:
        key = (finding.kind, finding.detail)
        if key in seen:
            continue
        seen.add(key)
        unique.append(finding)
    return unique


def high_risk(findings: list[HiddenContentFinding]) -> list[HiddenContentFinding]:
    return [finding for finding in findings if finding.risk == "high"]
