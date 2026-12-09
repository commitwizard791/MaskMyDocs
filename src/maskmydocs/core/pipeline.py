"""The MaskMyDocs facade used by the SDK, CLI, API and UI."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path

from maskmydocs.core.info import build_document_info
from maskmydocs.core.redactor import Redactor
from maskmydocs.core.scanner import Scanner
from maskmydocs.core.verifier import verify_output
from maskmydocs.detectors.custom import CustomRule, load_rule_dirs
from maskmydocs.detectors.registry import build_detectors
from maskmydocs.errors import DocumentError, MaskMyDocsError
from maskmydocs.models.entities import (
    Confidence,
    Detection,
    EntityType,
    RedactionStyle,
    mask_preview,
    resolve_entity_selection,
)
from maskmydocs.models.policy import Policy
from maskmydocs.models.results import (
    BatchItem,
    BatchResult,
    PrivacyAssessment,
    RedactionResult,
    RiskReport,
    ScanResult,
    VerificationReport,
)
from maskmydocs.plugins import load_detectors
from maskmydocs.privacy import audit, barcode
from maskmydocs.privacy import policies as policy_library
from maskmydocs.privacy.policies import get_policy
from maskmydocs.processors import SUPPORTED_EXTENSIONS, get_processor
from maskmydocs.processors.base import ProcessorOptions
from maskmydocs.pseudonymization.engine import Pseudonymizer

_IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".webp"}


@dataclass
class RedactionRegion:
    """A manual rectangle; page is 1-based, bbox uses PDF points or image pixels."""

    page: int
    bbox: tuple[float, float, float, float]


class MaskMyDocs:
    """Offline-first scanning, redaction and verification facade.

    A single instance keeps pseudonym mappings, so the same person or account
    gets the same synthetic label across every file processed by that instance.
    Instances are not thread-safe.
    """

    def __init__(
        self,
        *,
        ocr: bool = False,
        ocr_engine: str = "auto",
        ocr_languages: Sequence[str] | None = None,
        dpi: int = 200,
        max_pages: int = 500,
        max_file_size_mb: int = 100,
        entities: Sequence[str] | None = None,
        min_confidence: str = "review",
        rule_files: Sequence[str] | None = None,
        rules: Sequence[CustomRule] | None = None,
        enable_heuristics: bool = True,
        enable_india: bool = True,
        enable_ner: bool = False,
        ner_model: str = "en_core_web_sm",
        enable_presidio: bool = False,
        load_plugins: bool = True,
        plugin_paths: Sequence[str] | None = None,
        inspect_metadata: bool = True,
        local_only: bool = True,
    ) -> None:
        self.local_only = local_only
        self.processor_options = ProcessorOptions(
            ocr=ocr,
            ocr_engine=ocr_engine,
            ocr_languages=tuple(ocr_languages or ("eng",)),
            dpi=dpi,
            max_pages=max_pages,
            max_file_size_mb=max_file_size_mb,
        )

        custom_rules: list[CustomRule] = list(rules or [])
        if rule_files:
            custom_rules.extend(load_rule_dirs(list(rule_files)))

        extra_detectors = load_detectors(list(plugin_paths or [])) if load_plugins else []
        bundle = build_detectors(
            custom_rules=custom_rules,
            enable_heuristics=enable_heuristics,
            enable_india=enable_india,
            enable_ner=enable_ner,
            ner_model=ner_model,
            enable_presidio=enable_presidio,
            extra_detectors=extra_detectors,
        )
        self.detector_warnings = bundle.warnings
        self.pseudonymizer = Pseudonymizer()
        self.redactor = Redactor(self.pseudonymizer)
        self.scanner = Scanner(
            detectors=bundle.detectors,
            options=self.processor_options,
            entities=resolve_entity_selection(list(entities)) if entities else None,
            min_confidence=Confidence(min_confidence.lower()),
            inspect_metadata=inspect_metadata,
        )

    # ------------------------------------------------------------------ scan
    def scan(self, source: str | Path, *, entities: Sequence[str] | None = None) -> ScanResult:
        scanner = self.scanner
        if entities:
            scanner = Scanner(
                detectors=scanner.detectors,
                options=scanner.options,
                entities=resolve_entity_selection(list(entities)),
                min_confidence=scanner.min_confidence,
                inspect_metadata=scanner.inspect_metadata,
                inspect_hidden_content=scanner.inspect_hidden_content,
            )
        result = scanner.scan(source)
        if self.detector_warnings:
            result.warnings.extend(
                warning for warning in self.detector_warnings if warning not in result.warnings
            )
        return result

    # -------------------------------------------------------------- redaction
    def redact(
        self,
        source: str | Path,
        destination: str | Path,
        *,
        entities: Sequence[str] | None = None,
        style: str | RedactionStyle = RedactionStyle.BLACK_BOX,
        policy: str | Policy | None = None,
        detections: Sequence[Detection] | None = None,
        verify: bool = True,
        passport: bool = True,
        allow_original_overwrite: bool = False,
    ) -> RedactionResult:
        source_path = Path(source)
        destination_path = Path(destination)
        if not source_path.exists():
            raise DocumentError(f"Document not found: {source_path}")
        if source_path.resolve() == destination_path.resolve() and not allow_original_overwrite:
            raise DocumentError(
                "Refusing to overwrite the original document. Choose a different output path."
            )
        if destination_path.exists() and destination_path.is_dir():
            raise DocumentError(f"Output path is a directory: {destination_path}")

        style_enum = self._style(style)
        policy_obj = get_policy(policy) if isinstance(policy, str) else policy
        scan_result = self.scan(source_path, entities=entities)
        selected = list(detections) if detections is not None else list(scan_result.detections)
        if entities and detections is None:
            allowed = resolve_entity_selection(list(entities))
            selected = [item for item in selected if item.entity_type in allowed]

        selection = self.redactor.select(selected, style=style_enum, policy=policy_obj)
        processor = get_processor(source_path, self.processor_options)
        outcome = processor.redact(
            source_path, destination_path, selection.items, selection.dominant_style
        )

        warnings = list(scan_result.warnings) + list(outcome.warnings) + list(selection.warnings)

        verification: VerificationReport | None = None
        if verify:
            verification = verify_output(
                destination_path,
                source_path=source_path,
                detections=selection.detections,
                source_text_source=scan_result.text_source,
                source_ocr_used=scan_result.document.ocr_used,
                source_page_count=scan_result.document.page_count,
                source_has_text=scan_result.text_source == "native",
            )
            warnings.extend(verification.warnings)

        output_processor = get_processor(destination_path, self.processor_options)
        output_info = build_document_info(destination_path, output_processor)

        passport_obj = None
        if passport:
            passport_obj = audit.build_passport(
                document=output_info,
                source_document=source_path.name,
                detections=scan_result.detections,
                redacted=selection.detections,
                metadata=scan_result.metadata,
                metadata_sanitized=outcome.metadata_sanitized,
                hidden_inspected=True,
                verification=verification,
                styles={selection.dominant_style.value},
                warnings=warnings,
                scan_status=scan_result.scan_status,
            )

        return RedactionResult(
            output_path=str(destination_path),
            document=output_info,
            style=selection.dominant_style,
            entities_redacted=sum(1 for operation in outcome.operations if operation.applied),
            detections=selection.detections,
            operations=[operation.__dict__ for operation in outcome.operations],
            passport=passport_obj,
            verification=verification,
            warnings=warnings,
        )

    def redact_regions(
        self,
        source: str | Path,
        destination: str | Path,
        regions: Iterable[RedactionRegion | tuple[int, tuple[float, float, float, float]]],
        *,
        style: str | RedactionStyle = RedactionStyle.BLACK_BOX,
        verify: bool = True,
    ) -> RedactionResult:
        source_path = Path(source)
        destination_path = Path(destination)
        if source_path.resolve() == destination_path.resolve():
            raise DocumentError("Refusing to overwrite the original document.")
        normalized = [
            (region.page, region.bbox) if isinstance(region, RedactionRegion) else (region[0], region[1])
            for region in regions
        ]
        processor = get_processor(source_path, self.processor_options)
        outcome = processor.redact_regions(source_path, destination_path, normalized, self._style(style))
        verification = (
            verify_output(
                destination_path,
                source_path=source_path,
                source_page_count=processor.page_count(source_path),
            )
            if verify
            else None
        )
        output_processor = get_processor(destination_path, self.processor_options)
        return RedactionResult(
            output_path=str(destination_path),
            document=build_document_info(destination_path, output_processor),
            style=self._style(style),
            entities_redacted=len(outcome.operations),
            operations=[operation.__dict__ for operation in outcome.operations],
            verification=verification,
            warnings=outcome.warnings,
        )

    # ----------------------------------------------------------- verification
    def verify(
        self,
        output: str | Path,
        source: str | Path | None = None,
        *,
        entities: Sequence[str] | None = None,
    ) -> VerificationReport:
        output_path = Path(output)
        if source is None:
            return verify_output(output_path)
        scan_result = self.scan(source, entities=entities)
        return verify_output(
            output_path,
            source_path=source,
            detections=scan_result.detections,
            source_text_source=scan_result.text_source,
            source_ocr_used=scan_result.document.ocr_used,
            source_page_count=scan_result.document.page_count,
            source_has_text=scan_result.text_source == "native",
        )

    # ---------------------------------------------------------------- inspect
    def inspect(self, source: str | Path) -> RiskReport:
        path = Path(source)
        scan_result = self.scan(path)
        qr_findings: list[dict] = []
        warnings = list(scan_result.warnings)
        if path.suffix.lower() in _IMAGE_SUFFIXES:
            qr_findings, qr_warnings = barcode.inspect_barcodes(path)
            warnings.extend(qr_warnings)
        else:
            warnings.append(
                "QR/barcode inspection currently decodes raster images only."
            )
        report = audit.build_risk_report(
            document=scan_result.document,
            detections=scan_result.detections,
            metadata=scan_result.metadata,
            hidden_content=scan_result.hidden_content,
            qr_codes=qr_findings,
            warnings=warnings,
        )
        return report

    # ----------------------------------------------------------------- batch
    def batch(
        self,
        directory: str | Path,
        output_directory: str | Path | None = None,
        *,
        entities: Sequence[str] | None = None,
        style: str | RedactionStyle = RedactionStyle.BLACK_BOX,
        policy: str | Policy | None = None,
        recursive: bool = False,
        skip_existing: bool = False,
    ) -> BatchResult:
        source_dir = Path(directory)
        if not source_dir.is_dir():
            raise DocumentError(f"Batch directory not found: {source_dir}")
        out_dir = Path(output_directory) if output_directory else source_dir / "maskmydocs_output"
        out_dir.mkdir(parents=True, exist_ok=True)

        pattern = "**/*" if recursive else "*"
        candidates = sorted(
            path
            for path in source_dir.glob(pattern)
            if path.is_file()
            and path.suffix.lower() in SUPPORTED_EXTENSIONS
            and out_dir not in path.parents
        )
        result = BatchResult(directory=str(source_dir), output_directory=str(out_dir))
        for source in candidates:
            relative = source.relative_to(source_dir)
            destination = out_dir / relative.parent / f"{source.stem}_redacted{source.suffix}"
            if skip_existing and destination.exists():
                result.items.append(
                    BatchItem(source=str(source), status="skipped", output=str(destination))
                )
                continue
            try:
                redaction = self.redact(
                    source,
                    destination,
                    entities=entities,
                    style=style,
                    policy=policy,
                )
                result.items.append(
                    BatchItem(
                        source=str(source),
                        status="completed",
                        output=str(destination),
                        entities=len(redaction.detections),
                        verification_status=redaction.verification.status
                        if redaction.verification
                        else None,
                    )
                )
            except (MaskMyDocsError, OSError, ValueError) as exc:
                result.items.append(
                    BatchItem(source=str(source), status="failed", error=str(exc))
                )
        result.failures = sum(1 for item in result.items if item.status == "failed")
        result.processed = sum(1 for item in result.items if item.status == "completed")
        return result

    # -------------------------------------------------------------- policies
    @staticmethod
    def policies() -> list[dict]:
        return [
            {
                "name": policy.name,
                "description": policy.description,
                "applies_to": policy.applies_to,
                "rules": len(policy.rules),
                "default_action": policy.default_action.value,
            }
            for policy in sorted(
                policy_library.list_policies().values(), key=lambda item: item.name
            )
        ]

    @staticmethod
    def get_policy(name: str) -> Policy:
        return get_policy(name)

    @staticmethod
    def supported_extensions() -> list[str]:
        return sorted(SUPPORTED_EXTENSIONS)

    @staticmethod
    def _style(style: str | RedactionStyle) -> RedactionStyle:
        if isinstance(style, RedactionStyle):
            return style
        try:
            return RedactionStyle(str(style).lower())
        except ValueError as exc:
            raise MaskMyDocsError(
                f"Unknown redaction style {style!r}. Supported: "
                + ", ".join(item.value for item in RedactionStyle)
            ) from exc


__all__ = ["MaskMyDocs", "RedactionRegion", "PrivacyAssessment", "mask_preview", "EntityType"]
