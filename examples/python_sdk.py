"""End-to-end Python SDK example.

Run the synthetic document generator first::

    python scripts/generate_sample_documents.py
    python examples/python_sdk.py
    python examples/python_sdk.py path/to/document.pdf --policy minimal

Everything printed here is safe to paste into an issue: detections are masked and
the passport contains counts, not values.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from maskmydocs import MaskMyDocs

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "document",
        nargs="?",
        type=Path,
        default=ROOT / "examples" / "sample_documents" / "sample_invoice.pdf",
    )
    parser.add_argument("--policy", default="strict", help="Built-in policy name")
    parser.add_argument("--output", type=Path, default=None)
    args = parser.parse_args()

    source: Path = args.document
    if not source.exists():
        print(f"Document not found: {source}")
        print("Generate the synthetic samples with: python scripts/generate_sample_documents.py")
        return 2

    output = args.output or source.with_name(f"{source.stem}_redacted{source.suffix}")
    if output.resolve() == source.resolve():
        print("Refusing to overwrite the original; choose a different --output.")
        return 2

    engine = MaskMyDocs(entities=["contact", "identity", "financial", "india"])
    if engine.detector_warnings:
        print("Detector warnings:")
        for warning in engine.detector_warnings:
            print(f"  ! {warning}")

    # 1. Scan -----------------------------------------------------------------
    scan = engine.scan(source)
    print(f"\n== Scan: {scan.document.filename} ({scan.document.format}) ==")
    print(f"pages          : {scan.document.page_count}")
    print(f"text source    : {scan.text_source}")
    print(f"candidates     : {len(scan.detections)}")
    print(f"review needed  : {scan.review_required}")
    print(f"readiness      : {scan.privacy.readiness}")

    for entity, count in sorted(scan.counts_by_type.items()):
        print(f"  {entity:<18} {count}")

    print("\nmasked detections (never the original values):")
    for detection in scan.detections[:10]:
        print(
            f"  p{detection.page} {detection.entity_type.value:<14} "
            f"{detection.masked_value():<18} {detection.confidence.value:<6} "
            f"method={detection.method} rule={detection.rule}"
        )

    # 2. Redact with a policy -------------------------------------------------
    result = engine.redact(source, output, policy=args.policy)
    print(f"\n== Redaction: {result.output_path} ==")
    print(f"style          : {result.style.value}")
    print(f"entities       : {result.entities_redacted}")
    if result.verification:
        print(f"verification   : {result.verification.status}")
        for check in result.verification.checks:
            print(f"  [{check.status:<14}] {check.name}: {check.detail}")

    for warning in result.warnings:
        print(f"  ! {warning}")

    # 3. Re-verify against the original (independent of the redaction call) ----
    report = engine.verify(output, source)
    print(f"\n== Standalone verification: {report.status} ==")
    print(f"residual values: {report.residual_entities}")
    print(f"manual review  : {report.manual_review_required}")

    # 4. Privacy Passport -----------------------------------------------------
    if result.passport:
        passport_path = output.with_suffix(".passport.json")
        passport_path.write_text(
            json.dumps(result.passport.model_dump(mode="json"), indent=2), encoding="utf-8"
        )
        print(f"\npassport       : {passport_path}")
        print(f"privacy score  : {result.passport.privacy_score}")
        print(f"disclaimer     : {result.passport.disclaimer}")

    # 5. Risk inspector (before sharing) --------------------------------------
    risk = engine.inspect(source)
    print(f"\n== Risk inspector: {risk.risk_level} ==")
    for finding in risk.hidden_content:
        print(f"  [{finding.risk}] {finding.kind}: {finding.detail}")
    for warning in risk.warnings:
        print(f"  ! {warning}")

    return 1 if report.status == "failed" else 0


if __name__ == "__main__":
    raise SystemExit(main())
