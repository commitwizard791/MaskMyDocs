"""CSV and XLSX processing (cell-level extraction and redaction)."""

from __future__ import annotations

import csv
import io
from datetime import datetime
from pathlib import Path

import openpyxl
from openpyxl.styles import Alignment  # noqa: F401  (kept for downstream styling helpers)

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


class CsvProcessor(DocumentProcessor):
    format = "csv"
    extensions = {".csv", ".tsv"}

    @staticmethod
    def _delimiter(source: Path, sample: str) -> str:
        if source.suffix.lower() == ".tsv":
            return "\t"
        try:
            return csv.Sniffer().sniff(sample, delimiters=",;\t|").delimiter
        except csv.Error:
            return ","

    def extract(self, source: Path) -> ExtractedDocument:
        self.validate(source)
        raw = source.read_text(encoding="utf-8-sig", errors="replace")
        delimiter = self._delimiter(source, raw[:4096])
        units: list[TextUnit] = []
        rows = list(csv.reader(io.StringIO(raw), delimiter=delimiter))
        for row_index, row in enumerate(rows):
            for column_index, value in enumerate(row):
                if value and value.strip():
                    units.append(
                        TextUnit(
                            index=len(units),
                            page=1,
                            text=value,
                            locator={
                                "kind": "csv_cell",
                                "row": row_index,
                                "column": column_index,
                                "delimiter": delimiter,
                            },
                        )
                    )
        return ExtractedDocument(
            path=source,
            format="csv",
            page_count=1,
            units=units,
            text_source="native",
            warnings=[] if units else ["The CSV file contains no cells."],
        )

    def redact(
        self,
        source: Path,
        destination: Path,
        items: list[RedactionItem],
        style: RedactionStyle | None = None,
    ) -> RedactionOutcome:
        outcome = RedactionOutcome()
        raw = source.read_text(encoding="utf-8-sig", errors="replace")
        extraction = self.extract(source)
        delimiter = (
            extraction.units[0].locator["delimiter"] if extraction.units else self._delimiter(source, raw)
        )
        rows = list(csv.reader(io.StringIO(raw), delimiter=delimiter))
        by_unit = {unit.index: unit for unit in extraction.units}
        changed = 0
        for item in items:
            unit = by_unit.get(item.detection.unit)
            if unit is None:
                continue
            locator = unit.locator
            row_index, column_index = locator["row"], locator["column"]
            cell = rows[row_index][column_index]
            if item.detection.value in cell:
                rows[row_index][column_index] = cell.replace(
                    item.detection.value, item.replacement or "[REDACTED]"
                )
                changed += 1
            outcome.operations.append(
                RedactionOperation(
                    detection_id=item.detection.id,
                    entity_type=item.detection.entity_type.value,
                    page=1,
                    applied=True,
                    mechanism="csv_cell",
                )
            )
        buffer = io.StringIO()
        writer = csv.writer(buffer, delimiter=delimiter, lineterminator="\n")
        writer.writerows(rows)
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(buffer.getvalue(), encoding="utf-8")
        outcome.metadata_sanitized = True
        outcome.notes.append(f"{changed} cell(s) rewritten")
        return outcome


class XlsxProcessor(DocumentProcessor):
    format = "xlsx"
    extensions = {".xlsx", ".xlsm"}

    def extract(self, source: Path) -> ExtractedDocument:
        self.validate(source)
        try:
            workbook = openpyxl.load_workbook(source, data_only=False, read_only=False)
        except Exception as exc:
            raise DocumentError(f"{source.name} could not be opened: {exc}") from exc
        units: list[TextUnit] = []
        warnings: list[str] = []
        try:
            for sheet_index, sheet in enumerate(workbook.worksheets):
                if sheet.sheet_state != "visible":
                    warnings.append(f"Sheet {sheet.title!r} is hidden and was still scanned.")
                for row in sheet.iter_rows():
                    for cell in row:
                        value = cell.value
                        if value is None or isinstance(value, (int, float, datetime)):
                            continue
                        if not isinstance(value, str) or not value.strip():
                            continue
                        units.append(
                            TextUnit(
                                index=len(units),
                                page=sheet_index + 1,
                                text=value,
                                locator={
                                    "kind": "xlsx_cell",
                                    "sheet": sheet.title,
                                    "cell": cell.coordinate,
                                },
                            )
                        )
        finally:
            workbook.close()
        return ExtractedDocument(
            path=source,
            format="xlsx",
            page_count=len(workbook.worksheets) if workbook.worksheets else 1,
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
    ) -> RedactionOutcome:
        outcome = RedactionOutcome()
        workbook = openpyxl.load_workbook(source)
        extraction = self.extract(source)
        by_unit = {unit.index: unit for unit in extraction.units}
        changed = 0
        for item in items:
            unit = by_unit.get(item.detection.unit)
            if unit is None:
                continue
            locator = unit.locator
            sheet = workbook[locator["sheet"]]
            cell = sheet[locator["cell"]]
            value = cell.value
            if isinstance(value, str) and item.detection.value in value:
                cell.value = value.replace(item.detection.value, item.replacement or "[REDACTED]")
                changed += 1
            outcome.operations.append(
                RedactionOperation(
                    detection_id=item.detection.id,
                    entity_type=item.detection.entity_type.value,
                    page=unit.page,
                    applied=True,
                    mechanism="xlsx_cell",
                )
            )
        properties = workbook.properties
        for field in (
            "creator",
            "lastModifiedBy",
            "title",
            "subject",
            "keywords",
            "category",
            "description",
            "identifier",
            "language",
            "version",
        ):
            try:
                setattr(properties, field, "")
            except Exception:
                outcome.warnings.append(f"Workbook property {field} could not be cleared.")
        try:
            stamp = datetime(2000, 1, 1)
            properties.created = stamp
            properties.modified = stamp
            properties.lastPrinted = stamp
        except Exception:
            pass
        destination.parent.mkdir(parents=True, exist_ok=True)
        workbook.save(destination)
        workbook.close()
        outcome.metadata_sanitized = True
        outcome.notes.append(f"{changed} cell(s) rewritten")
        return outcome

    def read_metadata(self, source: Path) -> DocumentMetadata:
        fields: dict[str, str] = {}
        workbook = openpyxl.load_workbook(source, read_only=True)
        try:
            properties = workbook.properties
            for field in (
                "creator",
                "lastModifiedBy",
                "title",
                "subject",
                "keywords",
                "category",
                "description",
                "created",
                "modified",
                "company",
                "manager",
            ):
                try:
                    value = getattr(properties, field, None)
                except Exception:
                    value = None
                if value:
                    fields[field] = str(value)
        finally:
            workbook.close()
        return DocumentMetadata(fields=fields)

    def inspect_hidden(self, source: Path) -> list[HiddenContentFinding]:
        findings: list[HiddenContentFinding] = []
        workbook = openpyxl.load_workbook(source)
        try:
            for sheet in workbook.worksheets:
                if sheet.sheet_state != "visible":
                    findings.append(
                        HiddenContentFinding(
                            kind="hidden_sheet",
                            detail=f"Sheet {sheet.title!r} is hidden ({sheet.sheet_state}).",
                            risk="high",
                        )
                    )
                comments = [
                    cell.coordinate
                    for row in sheet.iter_rows()
                    for cell in row
                    if cell.comment is not None
                ]
                if comments:
                    findings.append(
                        HiddenContentFinding(
                            kind="cell_comments",
                            detail=f"Sheet {sheet.title!r} has {len(comments)} cell comment(s).",
                            risk="warning",
                        )
                    )
            if workbook.defined_names:
                findings.append(
                    HiddenContentFinding(
                        kind="defined_names",
                        detail=f"{len(workbook.defined_names)} defined name(s) present.",
                        risk="info",
                    )
                )
        finally:
            workbook.close()
        return findings
