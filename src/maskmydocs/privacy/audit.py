"""Privacy assessment, passport generation and human-readable reports."""

from __future__ import annotations

from collections.abc import Iterable

from maskmydocs.models.document import ExtractedDocument
from maskmydocs.models.entities import Detection, EntityType
from maskmydocs.models.results import (
    AssessmentCheck,
    DocumentInfo,
    HiddenContentFinding,
    MetadataReport,
    PrivacyAssessment,
    PrivacyPassport,
    RiskReport,
    VerificationReport,
)

HIGH_RISK_ENTITIES: set[EntityType] = {
    EntityType.AADHAAR,
    EntityType.PAN,
    EntityType.PASSPORT,
    EntityType.IN_PASSPORT,
    EntityType.CREDIT_CARD,
    EntityType.BANK_ACCOUNT,
    EntityType.IN_BANK_ACCOUNT,
    EntityType.IFSC,
    EntityType.UPI_ID,
    EntityType.SSN,
    EntityType.GSTIN,
    EntityType.DRIVING_LICENCE,
    EntityType.VOTER_ID,
    EntityType.IBAN,
}

_SCORE_METHODOLOGY = (
    "score = round(100 * passed_checks / applicable_checks) across sanitization checks "
    "(metadata, hidden content, residual values, output integrity). It does not measure "
    "detection recall and is not a security guarantee."
)


def _score(checks: list[AssessmentCheck]) -> int | None:
    applicable = [check for check in checks if check.status in {"passed", "warning", "failed"}]
    if not applicable:
        return None
    passed = sum(1 for check in applicable if check.status == "passed")
    return round(100 * passed / len(applicable))


def assess_scan(
    *,
    detections: list[Detection],
    metadata: MetadataReport,
    hidden_content: list[HiddenContentFinding],
    extraction: ExtractedDocument,
    warnings: list[str],
) -> PrivacyAssessment:
    checks: list[AssessmentCheck] = []

    if detections:
        high_risk = [item for item in detections if item.entity_type in HIGH_RISK_ENTITIES]
        checks.append(
            AssessmentCheck(
                name="sensitive_text_detected",
                status="warning",
                detail=(
                    f"{len(detections)} candidate(s) detected across "
                    f"{len({item.page for item in detections})} page(s); review before sharing."
                    + (f" {len(high_risk)} are high-risk identifiers." if high_risk else "")
                ),
            )
        )
    else:
        checks.append(
            AssessmentCheck(
                name="sensitive_text_detected",
                status="passed",
                detail="No supported entity patterns were detected. Absence is not proof of safety.",
            )
        )

    if metadata.inspected:
        risky = [entry for entry in metadata.entries if entry.risk in {"high", "medium"}]
        checks.append(
            AssessmentCheck(
                name="metadata_inspection",
                status="warning" if risky else "passed",
                detail=(
                    f"{len(risky)} metadata field(s) need review."
                    if risky
                    else "No risky metadata fields found."
                ),
            )
        )
    else:
        checks.append(
            AssessmentCheck(
                name="metadata_inspection",
                status="incomplete",
                detail="Metadata inspection was skipped.",
            )
        )

    if hidden_content:
        high = [item for item in hidden_content if item.risk == "high"]
        checks.append(
            AssessmentCheck(
                name="hidden_content",
                status="warning",
                detail=(
                    f"{len(hidden_content)} hidden-content finding(s)"
                    + (f", {len(high)} high risk" if high else "")
                    + "."
                ),
            )
        )
    else:
        checks.append(
            AssessmentCheck(
                name="hidden_content",
                status="passed",
                detail="No hidden content found by the available inspectors.",
            )
        )

    if extraction.ocr_used:
        quality = extraction.ocr_quality or {}
        low = [page for page, score in quality.items() if score and score < 60]
        checks.append(
            AssessmentCheck(
                name="ocr_quality",
                status="warning" if low else "passed",
                detail=(
                    f"Low OCR confidence on page(s): {', '.join(map(str, low))}."
                    if low
                    else "OCR produced usable text."
                ),
            )
        )
    elif extraction.text_source == "none":
        checks.append(
            AssessmentCheck(
                name="ocr_quality",
                status="incomplete",
                detail="No text layer and no OCR result; manual review is required.",
            )
        )
    else:
        checks.append(
            AssessmentCheck(
                name="ocr_quality",
                status="not_applicable",
                detail="Native text was available.",
            )
        )

    if warnings:
        checks.append(
            AssessmentCheck(
                name="processing_warnings",
                status="warning" if len(warnings) < 5 else "incomplete",
                detail=f"{len(warnings)} processing warning(s).",
            )
        )

    if any(check.status == "incomplete" for check in checks):
        readiness = "incomplete"
    elif any(check.status == "warning" for check in checks):
        readiness = "review_required"
    else:
        readiness = "ready"

    score = _score(checks)
    return PrivacyAssessment(
        readiness=readiness,  # type: ignore[arg-type]
        score=score,
        score_methodology=_SCORE_METHODOLOGY,
        checks=checks,
    )


def verification_score(verification: VerificationReport | None) -> int | None:
    if verification is None:
        return None
    return _score(
        [
            AssessmentCheck(name=check.name, status=check.status, detail=check.detail)  # type: ignore[arg-type]
            for check in verification.checks
        ]
    )


def build_passport(
    *,
    document: DocumentInfo,
    source_document: str | None,
    detections: list[Detection],
    redacted: list[Detection],
    metadata: MetadataReport,
    metadata_sanitized: bool,
    hidden_inspected: bool,
    verification: VerificationReport | None,
    styles: Iterable[str],
    warnings: list[str],
    scan_status: str = "completed",
) -> PrivacyPassport:
    counts: dict[str, int] = {}
    for detection in redacted:
        counts[detection.entity_type.value] = counts.get(detection.entity_type.value, 0) + 1
    return PrivacyPassport(
        document=document.filename,
        source_document=source_document,
        scan_status=scan_status,
        entities_detected=len(detections),
        entities_redacted=len(redacted),
        counts_by_type=counts,
        metadata_inspected=metadata.inspected,
        metadata_sanitized=metadata_sanitized,
        hidden_content_inspected=hidden_inspected,
        verification_status=verification.status if verification else "incomplete",
        manual_review_required=verification.manual_review_required if verification else True,
        redaction_styles=sorted(set(styles)),
        warnings=warnings,
        checks=verification.checks if verification else [],
        privacy_score=verification_score(verification),
        score_methodology=_SCORE_METHODOLOGY,
    )


def build_risk_report(
    *,
    document: DocumentInfo,
    detections: list[Detection],
    metadata: MetadataReport,
    hidden_content: list[HiddenContentFinding],
    qr_codes: list[dict],
    warnings: list[str],
) -> RiskReport:
    counts: dict[str, int] = {}
    for detection in detections:
        counts[detection.entity_type.value] = counts.get(detection.entity_type.value, 0) + 1

    high_entities = [item for item in detections if item.entity_type in HIGH_RISK_ENTITIES]
    high_hidden = [item for item in hidden_content if item.risk == "high"]
    high_meta = [entry for entry in metadata.entries if entry.risk == "high" and entry.present]
    if high_entities or high_hidden or high_meta:
        level = "high"
    elif detections or hidden_content or qr_codes:
        level = "medium"
    else:
        level = "low"

    checks = [
        AssessmentCheck(
            name="sensitive_text",
            status="warning" if high_entities else ("passed" if not detections else "warning"),
            detail=f"{len(high_entities)} high-risk identifier candidate(s)."
            if high_entities
            else f"{len(detections)} candidate(s).",
        ),
        AssessmentCheck(
            name="metadata",
            status="warning" if high_meta else "passed",
            detail=f"{len(high_meta)} high-risk metadata field(s).",
        ),
        AssessmentCheck(
            name="hidden_content",
            status="warning" if high_hidden else "passed",
            detail=f"{len(high_hidden)} high-risk hidden-content finding(s).",
        ),
        AssessmentCheck(
            name="qr_codes",
            status="warning" if qr_codes else "passed",
            detail=f"{len(qr_codes)} QR/barcode payload(s) decoded.",
        ),
    ]
    assessment = PrivacyAssessment(
        readiness="review_required" if level != "low" else "ready",
        score=_score(checks),
        score_methodology=_SCORE_METHODOLOGY,
        checks=checks,
    )
    return RiskReport(
        document=document,
        detections=detections,
        counts_by_type=counts,
        metadata=metadata,
        hidden_content=hidden_content,
        qr_codes=qr_codes,
        assessment=assessment,
        warnings=warnings,
        risk_level=level,  # type: ignore[arg-type]
    )


def render_markdown_report(passport: PrivacyPassport) -> str:
    """Human-readable report that never contains source values."""
    lines = [
        f"# Privacy Passport — {passport.document}",
        "",
        f"- Generated: {passport.generated_at}",
        f"- Tool: {passport.tool} {passport.tool_version}",
        f"- Scan status: {passport.scan_status}",
        f"- Entities detected: {passport.entities_detected}",
        f"- Entities redacted: {passport.entities_redacted}",
        f"- Metadata inspected: {'yes' if passport.metadata_inspected else 'no'}",
        f"- Metadata sanitized: {'yes' if passport.metadata_sanitized else 'no'}",
        f"- Verification: {passport.verification_status}",
        f"- Manual review required: {'yes' if passport.manual_review_required else 'no'}",
        "",
    ]
    if passport.counts_by_type:
        lines.extend(["## Entities by type", "", "| Entity | Count |", "|---|---|"])
        for entity, count in sorted(passport.counts_by_type.items()):
            lines.append(f"| {entity} | {count} |")
        lines.append("")
    if passport.checks:
        lines.extend(["## Checks", "", "| Check | Status | Detail |", "|---|---|---|"])
        for check in passport.checks:
            detail = check.detail.replace("|", "\\|")
            lines.append(f"| {check.name} | {check.status} | {detail} |")
        lines.append("")
    if passport.warnings:
        lines.extend(["## Warnings", ""])
        lines.extend(f"- {warning}" for warning in passport.warnings)
        lines.append("")
    if passport.privacy_score is not None:
        lines.extend(
            [
                f"Privacy score: **{passport.privacy_score}/100**",
                "",
                f"_{passport.score_methodology}_",
                "",
            ]
        )
    lines.extend(["---", "", passport.disclaimer, ""])
    return "\n".join(lines)
