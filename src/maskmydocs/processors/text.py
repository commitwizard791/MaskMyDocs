"""Plain text and Markdown processing."""

from __future__ import annotations

from pathlib import Path

from maskmydocs.models.document import ExtractedDocument, RedactionOperation, TextUnit
from maskmydocs.models.entities import RedactionStyle
from maskmydocs.processors.base import DocumentProcessor, RedactionItem, RedactionOutcome


class TextProcessor(DocumentProcessor):
    format = "text"
    extensions = {".txt", ".md", ".markdown", ".log", ".text"}

    def extract(self, source: Path) -> ExtractedDocument:
        self.validate(source)
        raw = source.read_text(encoding="utf-8", errors="replace")
        units = [
            TextUnit(index=index, page=1, text=line, locator={"kind": "line", "index": index})
            for index, line in enumerate(raw.splitlines())
        ]
        warnings = [] if units else ["The text file is empty."]
        return ExtractedDocument(
            path=source,
            format="text",
            page_count=1,
            units=units,
            text_source="native",
            warnings=warnings,
        )

    def redact(
        self,
        source: Path,
        destination: Path,
        items: list[RedactionItem],
        style: RedactionStyle | None = None,
    ) -> RedactionOutcome:  # type: ignore[override]

        outcome = RedactionOutcome()
        raw = source.read_text(encoding="utf-8", errors="replace")
        lines = raw.splitlines(keepends=True)
        replacements = 0
        for item in items:
            index = item.detection.unit
            if not 0 <= index < len(lines):
                continue
            replacement = item.replacement or "[REDACTED]"
            if item.detection.value in lines[index]:
                lines[index] = lines[index].replace(item.detection.value, replacement)
                replacements += 1
            outcome.operations.append(
                RedactionOperation(
                    detection_id=item.detection.id,
                    entity_type=item.detection.entity_type.value,
                    page=1,
                    applied=True,
                    mechanism="text_replace",
                )
            )
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text("".join(lines), encoding="utf-8")
        outcome.metadata_sanitized = True
        outcome.notes.append(f"{replacements} line(s) rewritten")
        return outcome
