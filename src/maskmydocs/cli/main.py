"""MaskMyDocs command-line interface."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import typer

from maskmydocs import __version__
from maskmydocs.config import Settings
from maskmydocs.core.pipeline import MaskMyDocs
from maskmydocs.detectors.custom import load_rules
from maskmydocs.errors import MaskMyDocsError
from maskmydocs.models.entities import RedactionStyle
from maskmydocs.models.policy import Policy
from maskmydocs.privacy import audit
from maskmydocs.privacy.policies import get_policy, list_policies

app = typer.Typer(
    add_completion=False,
    no_args_is_help=True,
    help="Offline-first PII detection, redaction and document privacy verification.",
)


def _print_version(value: bool) -> None:
    if value:
        typer.echo(f"MaskMyDocs {__version__} (Python {sys.version.split()[0]})")
        raise typer.Exit()


@app.callback()
def _main(
    show_version: bool = typer.Option(
        False,
        "--version",
        callback=_print_version,
        is_eager=True,
        help="Print the version and exit.",
    ),
) -> None:
    """Offline-first PII detection, redaction and document privacy verification."""


def _entities(raw: str | None) -> list[str] | None:
    if not raw:
        return None
    values = [part.strip() for part in raw.split(",") if part.strip()]
    return values or None


def _engine(
    *,
    ocr: bool,
    entities: str | None,
    rules: list[Path] | None,
    min_confidence: str,
    ner: bool = False,
) -> MaskMyDocs:
    settings = Settings.from_env()
    return MaskMyDocs(
        ocr=ocr or settings.ocr,
        ocr_languages=settings.ocr_languages,
        dpi=settings.dpi,
        max_pages=settings.max_pages,
        max_file_size_mb=settings.max_file_size_mb,
        entities=_entities(entities),
        min_confidence=min_confidence,
        rule_files=[str(path) for path in (rules or [])],
        enable_ner=ner or settings.enable_ner,
        enable_presidio=settings.enable_presidio,
    )


def _style(value: str) -> RedactionStyle:
    try:
        return RedactionStyle(value.lower())
    except ValueError:
        typer.secho(
            f"Unknown style {value!r}. Choose: {', '.join(item.value for item in RedactionStyle)}",
            err=True,
            fg=typer.colors.RED,
        )
        raise typer.Exit(2) from None


def _policy(name: str | None) -> Policy | None:
    return get_policy(name) if name else None


def _print_json(payload: dict | list) -> None:
    typer.echo(json.dumps(payload, indent=2, default=str))


def _fail(message: str, code: int = 2) -> None:
    typer.secho(message, err=True, fg=typer.colors.RED)
    raise typer.Exit(code)


@app.command()
def scan(
    path: Path = typer.Argument(..., help="Document to scan", exists=True, dir_okay=False),
    entities: str | None = typer.Option(None, help="Comma-separated entities or groups"),
    ocr: bool = typer.Option(False, "--ocr", help="Enable OCR for scanned documents"),
    rules: list[Path] = typer.Option(None, help="Custom rule file or directory (repeatable)"),
    min_confidence: str = typer.Option("review", help="review|low|medium|high"),
    json_output: bool = typer.Option(False, "--json", help="Emit JSON instead of text"),
    output: Path | None = typer.Option(None, "-o", "--output", help="Write the scan JSON report"),
) -> None:
    """Scan a document and list detected sensitive entities."""
    try:
        engine = _engine(
            ocr=ocr, entities=entities, rules=rules, min_confidence=min_confidence
        )
        result = engine.scan(path)
    except (MaskMyDocsError, ValueError) as exc:
        _fail(str(exc))

    payload = result.to_public_dict()
    if output:
        output.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")
    if json_output:
        _print_json(payload)
        return

    typer.echo(f"Document : {result.document.filename} ({result.document.format})")
    typer.echo(f"Pages    : {result.document.page_count}")
    typer.echo(f"Text     : {result.text_source}")
    typer.echo(f"Found    : {len(result.detections)} candidate(s)")
    for entity, count in sorted(result.counts_by_type.items()):
        typer.echo(f"  - {entity:<20} {count}")
    typer.echo(f"Review   : {result.review_required} detection(s) need manual review")
    typer.echo(f"Privacy  : {result.privacy.readiness}")
    if result.warnings:
        typer.echo("Warnings :")
        for warning in result.warnings:
            typer.echo(f"  ! {warning}")


@app.command()
def redact(
    path: Path = typer.Argument(..., exists=True, dir_okay=False),
    output: Path | None = typer.Option(None, "-o", "--output", help="Output document path"),
    entities: str | None = typer.Option(None, help="Comma-separated entities or groups"),
    style: str = typer.Option("black_box", help="black_box|remove|partial_mask|label|pseudonym"),
    policy: str | None = typer.Option(None, help="Built-in or YAML policy name"),
    ocr: bool = typer.Option(False, "--ocr"),
    rules: list[Path] = typer.Option(None, help="Custom rule file or directory"),
    passport_path: Path | None = typer.Option(None, "--passport", help="Write Privacy Passport JSON"),
    report_path: Path | None = typer.Option(None, "--report", help="Write Markdown privacy report"),
    no_verify: bool = typer.Option(False, "--no-verify", help="Skip output verification"),
    json_output: bool = typer.Option(False, "--json"),
    fail_on_review: bool = typer.Option(
        False, "--fail-on-review", help="Exit 3 when manual review is required"
    ),
) -> None:
    """Permanently redact detected entities and verify the exported file."""
    if policy:
        try:
            get_policy(policy)
        except MaskMyDocsError as exc:
            _fail(str(exc))
    destination = output or path.with_name(f"{path.stem}_redacted{path.suffix}")
    try:
        engine = _engine(ocr=ocr, entities=entities, rules=rules, min_confidence="review")
        result = engine.redact(
            path,
            destination,
            entities=_entities(entities),
            style=_style(style),
            policy=policy,
            verify=not no_verify,
        )
    except (MaskMyDocsError, ValueError) as exc:
        _fail(str(exc))

    if passport_path and result.passport:
        passport_path.write_text(
            json.dumps(result.passport.model_dump(mode="json"), indent=2), encoding="utf-8"
        )
    if report_path and result.passport:
        report_path.write_text(audit.render_markdown_report(result.passport), encoding="utf-8")

    if json_output:
        _print_json(result.to_public_dict())
    else:
        typer.secho(f"Sanitized: {result.output_path}", fg=typer.colors.GREEN)
        typer.echo(f"Entities redacted: {result.entities_redacted}")
        if result.verification:
            typer.echo(f"Verification: {result.verification.status}")
            for check in result.verification.checks:
                marker = "ok" if check.status == "passed" else check.status
                typer.echo(f"  [{marker}] {check.name}: {check.detail}")
        for warning in result.warnings:
            typer.secho(f"! {warning}", fg=typer.colors.YELLOW)

    verification = result.verification
    if verification and verification.status == "failed":
        raise typer.Exit(1)
    if verification and verification.manual_review_required and fail_on_review:
        raise typer.Exit(3)


@app.command()
def verify(
    path: Path = typer.Argument(..., exists=True, dir_okay=False),
    source: Path | None = typer.Option(None, "--source", exists=True, dir_okay=False),
    entities: str | None = typer.Option(None),
    json_output: bool = typer.Option(False, "--json"),
) -> None:
    """Verify an exported document (optionally against its original)."""
    try:
        engine = _engine(ocr=False, entities=entities, rules=None, min_confidence="review")
        report = engine.verify(path, source, entities=_entities(entities))
    except (MaskMyDocsError, ValueError) as exc:
        _fail(str(exc))

    if json_output:
        _print_json(report.model_dump(mode="json"))
    else:
        typer.echo(f"Document: {report.document.filename}")
        typer.echo(f"Status  : {report.status}")
        for check in report.checks:
            typer.echo(f"  [{check.status}] {check.name}: {check.detail}")
        if report.unsupported:
            typer.echo(f"Unsupported: {', '.join(report.unsupported)}")
    if report.status == "failed":
        raise typer.Exit(1)


@app.command()
def batch(
    directory: Path = typer.Argument(..., exists=True, file_okay=False),
    output_dir: Path | None = typer.Option(None, "--output-dir", "-o"),
    entities: str | None = typer.Option(None),
    style: str = typer.Option("black_box"),
    policy: str | None = typer.Option(None),
    recursive: bool = typer.Option(False, "--recursive"),
    report: Path | None = typer.Option(None, "--report", help="Write batch summary JSON"),
    json_output: bool = typer.Option(False, "--json"),
) -> None:
    """Sanitize every supported document in a directory."""
    try:
        engine = _engine(ocr=False, entities=entities, rules=None, min_confidence="review")
        result = engine.batch(
            directory,
            output_dir,
            entities=_entities(entities),
            style=_style(style),
            policy=_policy(policy),
            recursive=recursive,
        )
    except (MaskMyDocsError, ValueError) as exc:
        _fail(str(exc))

    payload = result.model_dump(mode="json")
    if report:
        report.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    if json_output:
        _print_json(payload)
    else:
        typer.echo(f"Processed: {result.processed}  Failed: {result.failures}")
        for item in result.items:
            marker = "ok" if item.status == "completed" else item.status
            typer.echo(f"  [{marker}] {item.source} -> {item.output or item.error}")
    if result.failures:
        raise typer.Exit(1)


@app.command()
def report(
    path: Path = typer.Argument(..., exists=True, dir_okay=False),
    output: Path | None = typer.Option(None, "-o", "--output"),
    entities: str | None = typer.Option(None),
    ocr: bool = typer.Option(False, "--ocr"),
    json_output: bool = typer.Option(False, "--json"),
) -> None:
    """Produce a pre-redaction privacy risk report (no values included)."""
    try:
        engine = _engine(ocr=ocr, entities=entities, rules=None, min_confidence="review")
        scan_result = engine.scan(path)
        passport = audit.build_passport(
            document=scan_result.document,
            source_document=None,
            detections=scan_result.detections,
            redacted=[],
            metadata=scan_result.metadata,
            metadata_sanitized=False,
            hidden_inspected=True,
            verification=None,
            styles=[],
            warnings=scan_result.warnings,
            scan_status=scan_result.scan_status,
        )
    except (MaskMyDocsError, ValueError) as exc:
        _fail(str(exc))

    markdown = audit.render_markdown_report(passport)
    if output:
        output.write_text(markdown, encoding="utf-8")
    if json_output:
        _print_json(passport.model_dump(mode="json"))
    else:
        typer.echo(markdown)


@app.command()
def inspect(
    path: Path = typer.Argument(..., exists=True, dir_okay=False),
    entities: str | None = typer.Option(None),
    ocr: bool = typer.Option(False, "--ocr"),
    rules: list[Path] = typer.Option(None),
    json_output: bool = typer.Option(False, "--json"),
    output: Path | None = typer.Option(None, "-o", "--output"),
    fail_on: str = typer.Option("", help="Exit 1 when risk level is at least low|medium|high"),
) -> None:
    """Run the Privacy Risk Inspector (text, metadata, hidden content, QR codes)."""
    try:
        engine = _engine(ocr=ocr, entities=entities, rules=rules, min_confidence="review")
        risk = engine.inspect(path)
    except (MaskMyDocsError, ValueError) as exc:
        _fail(str(exc))

    payload = risk.to_public_dict()
    if output:
        output.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")
    if json_output:
        _print_json(payload)
    else:
        typer.echo(f"Document: {risk.document.filename}")
        typer.echo(f"Risk    : {risk.risk_level}")
        typer.echo(f"Entities: {sum(risk.counts_by_type.values())}")
        for entity, count in sorted(risk.counts_by_type.items()):
            typer.echo(f"  - {entity:<20} {count}")
        for finding in risk.hidden_content:
            typer.echo(f"  [{finding.risk}] {finding.kind}: {finding.detail}")
        if risk.qr_codes:
            typer.echo(f"QR/barcodes: {len(risk.qr_codes)}")
        for warning in risk.warnings:
            typer.secho(f"! {warning}", fg=typer.colors.YELLOW)

    levels = {"low": 0, "medium": 1, "high": 2}
    if fail_on and levels.get(risk.risk_level, 0) >= levels.get(fail_on, 99):
        raise typer.Exit(1)


@app.command("policies")
def policies_command(
    json_output: bool = typer.Option(False, "--json"),
) -> None:
    """List built-in Smart Privacy Policies."""
    entries = MaskMyDocs.policies()
    if json_output:
        _print_json(entries)
        return
    for entry in entries:
        typer.secho(entry["name"], bold=True)
        typer.echo(f"  {entry['description']}")
        typer.echo(f"  rules: {entry['rules']}, default: {entry['default_action']}")


@app.command("rules")
def rules_command(
    path: Path = typer.Argument(..., exists=True, dir_okay=False),
    json_output: bool = typer.Option(False, "--json"),
) -> None:
    """Validate a custom detection rule file."""
    try:
        loaded = load_rules(path)
    except MaskMyDocsError as exc:
        _fail(str(exc))
    payload = {"path": str(path), "rules": len(loaded), "names": [rule.name for rule in loaded]}
    if json_output:
        _print_json(payload)
    else:
        typer.secho(f"{len(loaded)} rule(s) valid", fg=typer.colors.GREEN)
        for rule in loaded:
            typer.echo(f"  - {rule.name} ({rule.entity}, {rule.validator})")


@app.command("formats")
def formats_command() -> None:
    """List supported document formats."""
    typer.echo(", ".join(MaskMyDocs.supported_extensions()))


@app.command()
def version() -> None:
    """Print the version."""
    typer.echo(f"MaskMyDocs {__version__} (Python {sys.version.split()[0]})")


@app.command("policies-from-file")
def policies_from_file(path: Path = typer.Argument(..., exists=True, dir_okay=False)) -> None:
    """Validate a policy YAML file."""
    from maskmydocs.privacy.policies import load_policy_file

    try:
        policy = load_policy_file(path)
    except MaskMyDocsError as exc:
        _fail(str(exc))
    typer.secho(f"Policy {policy.name!r} valid with {len(policy.rules)} rule(s)", fg=typer.colors.GREEN)


@app.command("list-policies")
def list_policies_command() -> None:
    """Print the names of available policies."""
    typer.echo(", ".join(sorted(list_policies())))


if __name__ == "__main__":  # pragma: no cover
    app()
