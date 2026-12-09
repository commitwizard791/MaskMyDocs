"""DOCX extraction, run-preserving redaction and metadata sanitization."""

from __future__ import annotations

import io
import re
import shutil
import zipfile
from datetime import datetime
from pathlib import Path

import docx
from docx.document import Document as DocxDocument
from docx.table import _Cell
from docx.text.paragraph import Paragraph

from maskmydocs.errors import DocumentError
from maskmydocs.models.document import (
    DocumentMetadata,
    ExtractedDocument,
    RedactionOperation,
    TextUnit,
)
from maskmydocs.models.entities import RedactionStyle
from maskmydocs.models.results import HiddenContentFinding
from maskmydocs.processors.base import DocumentProcessor, RedactionItem, RedactionOutcome

_COMMENT_PARTS = ("word/comments", "word/people.xml")
_SANITIZED_APP_XML = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
    '<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties"'
    ' xmlns:vt="http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes">'
    '<Application>MaskMyDocs</Application></Properties>'
)
_SENSITIVE_CORE_FIELDS = (
    "author",
    "last_modified_by",
    "comments",
    "keywords",
    "category",
    "subject",
    "title",
    "identifier",
    "content_status",
    "version",
)


class DocxProcessor(DocumentProcessor):
    format = "docx"
    extensions = {".docx"}

    def validate(self, source: Path) -> list[str]:
        super().validate(source)
        try:
            with zipfile.ZipFile(source) as archive:
                if "word/document.xml" not in archive.namelist():
                    raise DocumentError(f"{source.name} is not a valid DOCX file")
        except zipfile.BadZipFile as exc:
            raise DocumentError(f"{source.name} is not a valid DOCX file: {exc}") from exc
        return []

    def extract(self, source: Path) -> ExtractedDocument:
        self.validate(source)
        document = docx.Document(str(source))
        units: list[TextUnit] = []
        warnings: list[str] = []

        for index, paragraph in enumerate(document.paragraphs):
            if paragraph.text.strip():
                units.append(
                    TextUnit(
                        index=len(units),
                        page=1,
                        text=paragraph.text,
                        locator={"kind": "body", "index": index},
                    )
                )

        for table_index, table in enumerate(document.tables):
            for row_index, row in enumerate(table.rows):
                for cell_index, cell in enumerate(row.cells):
                    for paragraph_index, paragraph in enumerate(cell.paragraphs):
                        if not paragraph.text.strip():
                            continue
                        units.append(
                            TextUnit(
                                index=len(units),
                                page=1,
                                text=paragraph.text,
                                locator={
                                    "kind": "table",
                                    "table": table_index,
                                    "row": row_index,
                                    "cell": cell_index,
                                    "paragraph": paragraph_index,
                                },
                            )
                        )

        for section_index, section in enumerate(document.sections):
            for part_name, part in (("header", section.header), ("footer", section.footer)):
                if part.is_linked_to_previous:
                    continue
                for paragraph_index, paragraph in enumerate(part.paragraphs):
                    if not paragraph.text.strip():
                        continue
                    units.append(
                        TextUnit(
                            index=len(units),
                            page=1,
                            text=paragraph.text,
                            locator={
                                "kind": part_name,
                                "section": section_index,
                                "index": paragraph_index,
                            },
                        )
                    )

        if not units:
            warnings.append("No text was found in this DOCX file.")
        return ExtractedDocument(
            path=source,
            format="docx",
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
        style: RedactionStyle,
    ) -> RedactionOutcome:
        outcome = RedactionOutcome()
        document = docx.Document(str(source))
        extraction = self.extract(source)
        by_unit = {unit.index: unit for unit in extraction.units}

        grouped: dict[int, list[RedactionItem]] = {}
        for item in items:
            unit = by_unit.get(item.detection.unit)
            if unit is None:
                outcome.operations.append(
                    RedactionOperation(
                        detection_id=item.detection.id,
                        entity_type=item.detection.entity_type.value,
                        page=1,
                        applied=False,
                        mechanism="docx_text",
                        note="source text span no longer exists",
                    )
                )
                continue
            grouped.setdefault(unit.index, []).append(item)

        for unit_index, unit_items in grouped.items():
            unit = by_unit[unit_index]
            paragraph = self._paragraph_for(document, unit.locator)
            if paragraph is None:
                for item in unit_items:
                    outcome.operations.append(
                        RedactionOperation(
                            detection_id=item.detection.id,
                            entity_type=item.detection.entity_type.value,
                            page=1,
                            applied=False,
                            mechanism="docx_text",
                            note="paragraph not found during redaction",
                        )
                    )
                continue
            for item in unit_items:
                replacement = item.replacement or "[REDACTED]"
                replaced = self._replace_in_paragraph(paragraph, item.detection.value, replacement)
                outcome.operations.append(
                    RedactionOperation(
                        detection_id=item.detection.id,
                        entity_type=item.detection.entity_type.value,
                        page=1,
                        applied=replaced,
                        mechanism="docx_text",
                        note=None if replaced else "value not found in the paragraph text",
                    )
                )
                if not replaced:
                    outcome.warnings.append(
                        "A DOCX detection could not be replaced; the text may span "
                        "multiple paragraphs or fields."
                    )

        self._sanitize_properties(document, outcome)
        destination.parent.mkdir(parents=True, exist_ok=True)
        buffer = io.BytesIO()
        document.save(buffer)
        destination.write_bytes(buffer.getvalue())
        removed = self._strip_parts(destination, _COMMENT_PARTS)
        outcome.hidden_content_handled.extend(removed)
        if any(name.startswith("word/comments") or name == "word/people.xml" for name in removed):
            outcome.notes.append(
                "Comments and reviewer identities were removed from the DOCX package."
            )
        outcome.metadata_sanitized = True
        return outcome

    @staticmethod
    def _paragraph_for(document: DocxDocument, locator: dict) -> Paragraph | None:
        kind = locator.get("kind")
        try:
            if kind == "body":
                return document.paragraphs[locator["index"]]
            if kind == "table":
                cell: _Cell = document.tables[locator["table"]].rows[locator["row"]].cells[
                    locator["cell"]
                ]
                return cell.paragraphs[locator["paragraph"]]
            if kind in {"header", "footer"}:
                section = document.sections[locator["section"]]
                part = section.header if kind == "header" else section.footer
                return part.paragraphs[locator["index"]]
        except (IndexError, KeyError):
            return None
        return None

    @staticmethod
    def _replace_in_paragraph(paragraph: Paragraph, needle: str, replacement: str) -> bool:
        if not needle or needle not in paragraph.text:
            return False
        # Replace every occurrence: leaving a second copy of a sensitive value
        # behind because the user only selected one detection would be a data leak.
        if "".join(run.text for run in paragraph.runs) != paragraph.text:
            # python-docx joins runs directly, but hyperlinks/fields break the
            # mapping; fall back to whole-paragraph replacement.
            paragraph.text = paragraph.text.replace(needle, replacement)
            return True
        guard = 0
        while needle in paragraph.text and guard < 20:
            guard += 1
            text = "".join(run.text for run in paragraph.runs)
            start = text.find(needle)
            end = start + len(needle)
            position = 0
            first = True
            for run in paragraph.runs:
                run_text = run.text
                run_start, run_end = position, position + len(run_text)
                position = run_end
                if run_end <= start or run_start >= end:
                    continue
                local_start = max(start, run_start) - run_start
                local_end = min(end, run_end) - run_start
                if first:
                    run.text = run_text[:local_start] + replacement + run_text[local_end:]
                    first = False
                else:
                    run.text = run_text[:local_start] + run_text[local_end:]
        return True

    def _sanitize_properties(self, document: DocxDocument, outcome: RedactionOutcome) -> None:
        properties = document.core_properties
        for field in _SENSITIVE_CORE_FIELDS:
            try:
                setattr(properties, field, "")
            except Exception:
                outcome.warnings.append(f"DOCX property {field} could not be cleared.")
        try:
            # A fixed constant removes the original creation/edit timeline.
            stamp = datetime(2000, 1, 1)
            properties.created = stamp
            properties.modified = stamp
            properties.last_printed = stamp
            properties.revision = 1
        except Exception:
            pass

    @staticmethod
    def _strip_parts(path: Path, prefixes: tuple[str, ...]) -> list[str]:
        """Remove review parts and sanitise app properties without breaking the package.

        A DOCX is an OPC zip. Deleting a part while leaving its relationship behind
        makes the file unreadable, so relationships and content-type overrides are
        cleaned up in the same pass and app.xml is emptied rather than removed.
        """
        removed: list[str] = []
        temp_path = path.with_suffix(path.suffix + ".tmp")
        try:
            with zipfile.ZipFile(path) as source_zip:
                entries = {entry.filename: source_zip.read(entry.filename) for entry in source_zip.infolist()}
                infos = {entry.filename: entry for entry in source_zip.infolist()}

            drop = {
                name
                for name in entries
                if any(name.startswith(prefix) for prefix in prefixes)
                or name == "docProps/custom.xml"
            }
            if "docProps/app.xml" in entries:
                entries["docProps/app.xml"] = _SANITIZED_APP_XML.encode("utf-8")
                removed.append("docProps/app.xml")
            for name in drop:
                entries.pop(name, None)
                removed.append(name)

            dropped_basenames = {name.rsplit("/", 1)[-1] for name in drop}
            dropped_basenames.add("custom.xml")

            def _relationship_replacer(match: re.Match[str]) -> str:
                tag = match.group(0)
                target = re.search(r'Target="([^"]+)"', tag)
                if not target:
                    return tag
                basename = target.group(1).rsplit("/", 1)[-1]
                if basename in dropped_basenames or basename.startswith("comments"):
                    return ""
                return tag

            for name in [entry for entry in entries if entry.endswith(".rels")]:
                text = entries[name].decode("utf-8")
                updated = re.sub(r"<Relationship\b[^>]*/>", _relationship_replacer, text)
                entries[name] = updated.encode("utf-8")

            content_types = entries.get("[Content_Types].xml")
            if content_types is not None:
                text = content_types.decode("utf-8")
                removed_part_names = {"/" + name for name in drop}
                for part in removed_part_names:
                    text = re.sub(
                        rf'<Override[^>]*PartName="{re.escape(part)}"[^>]*/>', "", text
                    )
                entries["[Content_Types].xml"] = text.encode("utf-8")

            with zipfile.ZipFile(temp_path, "w", zipfile.ZIP_DEFLATED) as target_zip:
                for name, blob in entries.items():
                    target_zip.writestr(infos[name], blob)
            shutil.move(str(temp_path), str(path))
        except Exception:
            temp_path.unlink(missing_ok=True)
            return []
        return removed

    def read_metadata(self, source: Path) -> DocumentMetadata:
        fields: dict[str, str] = {}
        document = docx.Document(str(source))
        properties = document.core_properties
        mapping = {
            "author": properties.author,
            "last_modified_by": properties.last_modified_by,
            "title": properties.title,
            "subject": properties.subject,
            "keywords": properties.keywords,
            "category": properties.category,
            "comments": properties.comments,
            "created": properties.created,
            "modified": properties.modified,
            "revision": properties.revision,
        }
        for key, value in mapping.items():
            if value not in (None, "", 0):
                fields[key] = str(value)
        app: dict[str, str] = {}
        try:
            with zipfile.ZipFile(source) as archive:
                if "docProps/app.xml" in archive.namelist():
                    raw = archive.read("docProps/app.xml").decode("utf-8", "ignore")
                    for tag in ("Company", "Manager", "Application", "Template"):
                        match = re.search(rf"<{tag}>(.*?)</{tag}>", raw)
                        if match and match.group(1).strip():
                            app[tag.lower()] = match.group(1)
        except Exception:
            pass
        return DocumentMetadata(fields=fields, app_properties=app)

    def inspect_hidden(self, source: Path) -> list[HiddenContentFinding]:
        findings: list[HiddenContentFinding] = []
        try:
            with zipfile.ZipFile(source) as archive:
                names = archive.namelist()
                if any(name.startswith("word/comments") for name in names):
                    findings.append(
                        HiddenContentFinding(
                            kind="comments",
                            detail="Document contains comments (author names and notes).",
                            risk="high",
                        )
                    )
                if any(name.startswith("word/embeddings") for name in names):
                    findings.append(
                        HiddenContentFinding(
                            kind="embeddings",
                            detail="Document embeds other files or objects.",
                            risk="high",
                        )
                    )
                if any(name.startswith("customXml") for name in names):
                    findings.append(
                        HiddenContentFinding(
                            kind="custom_xml",
                            detail="Custom XML parts may contain hidden document data.",
                            risk="info",
                        )
                    )
                if "docProps/app.xml" in names:
                    raw = archive.read("docProps/app.xml").decode("utf-8", "ignore")
                    for tag in ("Company", "Manager"):
                        match = re.search(rf"<{tag}>(.*?)</{tag}>", raw)
                        if match and match.group(1).strip():
                            findings.append(
                                HiddenContentFinding(
                                    kind=f"app_property:{tag.lower()}",
                                    detail=f"Document property {tag} is populated.",
                                    risk="warning",
                                )
                            )
                if "word/document.xml" in names:
                    document_xml = archive.read("word/document.xml").decode("utf-8", "ignore")
                    if "<w:vanish" in document_xml:
                        findings.append(
                            HiddenContentFinding(
                                kind="hidden_runs",
                                detail="Hidden (vanished) text runs are present.",
                                risk="high",
                            )
                        )
                    if "w:trackRevisions" in document_xml or "<w:ins " in document_xml:
                        findings.append(
                            HiddenContentFinding(
                                kind="tracked_changes",
                                detail="Tracked changes or revision marks are present.",
                                risk="warning",
                            )
                        )
        except zipfile.BadZipFile as exc:
            raise DocumentError(f"{source.name} is not a valid DOCX file") from exc
        return findings
