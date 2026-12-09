"""Measure MaskMyDocs scan/redact time on synthetic documents.

The benchmark is deliberately small and reproducible: it builds documents in a
temporary directory, warms the engine once, then times each operation. Results
depend on hardware, Python build, PyMuPDF version and OCR availability, so treat
the numbers as indicative of this machine only.

Usage::

    python benchmarks/benchmark.py
    python benchmarks/benchmark.py --iterations 5 --json benchmarks/results.json
"""

from __future__ import annotations

import argparse
import json
import platform
import statistics
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

import pymupdf  # noqa: E402
from generate_sample_documents import (  # noqa: E402
    make_csv,
    make_docx,
    make_pdf,
    make_text,
    make_xlsx,
)

from maskmydocs import __version__  # noqa: E402
from maskmydocs.core.pipeline import MaskMyDocs  # noqa: E402


def _measure(operation, iterations: int) -> tuple[list[float], object]:
    """Time ``operation`` ``iterations`` times after one warm-up run."""
    operation()  # warm-up: import caches, font loading, regex compilation
    durations: list[float] = []
    result = None
    for _ in range(iterations):
        start = time.perf_counter()
        result = operation()
        durations.append(time.perf_counter() - start)
    return durations, result


def _stats(durations: list[float]) -> dict:
    return {
        "runs": len(durations),
        "median_seconds": round(statistics.median(durations), 4),
        "min_seconds": round(min(durations), 4),
        "max_seconds": round(max(durations), 4),
    }


def run(iterations: int, pdf_pages: int) -> dict:
    workdir = Path(tempfile.mkdtemp(prefix="maskmydocs_bench_"))
    engine = MaskMyDocs()

    cases: list[dict] = []

    def add_case(name: str, path: Path, suffix: str, units: int, unit_label: str) -> None:
        scan_durations, scan_result = _measure(lambda: engine.scan(path), iterations)
        scan_stats = _stats(scan_durations)

        def redact_once() -> object:
            destination = workdir / f"out_{name}{path.suffix}"
            return engine.redact(path, destination)

        redact_durations, redact_result = _measure(redact_once, iterations)
        redact_stats = _stats(redact_durations)

        verification = getattr(redact_result, "verification", None)
        cases.append(
            {
                "case": name,
                "format": suffix,
                unit_label: units,
                "bytes": path.stat().st_size,
                "entities_detected": len(scan_result.detections),
                "entities_redacted": redact_result.entities_redacted,
                "verification_status": verification.status if verification else None,
                "scan": scan_stats,
                "redact": redact_stats,
                "redact_per_unit_seconds": round(redact_stats["median_seconds"] / units, 5),
                "units_per_second": round(units / redact_stats["median_seconds"], 1),
            }
        )

    add_case("pdf_1_page", make_pdf(workdir / "b1.pdf", pages=1), "pdf", 1, "pages")
    add_case(
        f"pdf_{pdf_pages}_pages",
        make_pdf(workdir / f"b{pdf_pages}.pdf", pages=pdf_pages),
        "pdf",
        pdf_pages,
        "pages",
    )
    text_path = make_text(workdir / "notes.txt", repeats=40)
    add_case("txt_40_blocks", text_path, "txt", 40, "blocks")
    add_case("csv_4_rows", make_csv(workdir / "contacts.csv"), "csv", 4, "rows")
    add_case("xlsx_3_rows", make_xlsx(workdir / "ledger.xlsx"), "xlsx", 3, "rows")
    add_case("docx_1_page", make_docx(workdir / "resume.docx"), "docx", 1, "pages")

    return {
        "generated_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "tool": "MaskMyDocs",
        "tool_version": __version__,
        "environment": {
            "python": platform.python_version(),
            "implementation": platform.python_implementation(),
            "platform": platform.platform(),
            "machine": platform.machine(),
            "processor": platform.processor() or "unknown",
            "pymupdf": pymupdf.__version__,
            "cpu_count": __import__("os").cpu_count(),
            "ocr_enabled": False,
        },
        "method": (
            "One warm-up run, then N timed runs per operation on synthetic documents "
            "generated in a temporary directory. Scan and redact are measured "
            "separately; redact includes verification of the export."
        ),
        "cases": cases,
    }


def render_table(report: dict) -> str:
    lines = [
        "| Case | Units | Candidates | Redacted | Scan (s, median) | Redact+verify (s, median) | Units/s | Verification |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for case in report["cases"]:
        units = case.get("pages") or case.get("blocks") or case.get("rows") or 1
        lines.append(
            "| {case} | {units} | {detected} | {redacted} | {scan:.3f} | {redact:.3f} | {rate} | {status} |".format(
                case=case["case"],
                units=units,
                detected=case["entities_detected"],
                redacted=case["entities_redacted"],
                scan=case["scan"]["median_seconds"],
                redact=case["redact"]["median_seconds"],
                rate=case["units_per_second"],
                status=case["verification_status"],
            )
        )
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--iterations", type=int, default=3, help="Timed runs per operation")
    parser.add_argument("--pages", type=int, default=10, help="Page count for the large PDF case")
    parser.add_argument("--json", type=Path, default=None, help="Write the raw report as JSON")
    args = parser.parse_args()

    report = run(max(1, args.iterations), max(1, args.pages))
    environment = report["environment"]
    print(
        f"MaskMyDocs {report['tool_version']} | Python {environment['python']} | "
        f"{environment['platform']} | {environment['cpu_count']} CPUs | "
        f"PyMuPDF {environment['pymupdf']}"
    )
    print(f"Iterations per operation: {args.iterations}\n")
    print(render_table(report))
    print(
        "\nScan and redact are single-process, single-threaded. Redact includes "
        "verification of the exported document. OCR is disabled because no OCR "
        "engine is required for these results."
    )
    if args.json:
        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(f"\nWrote {args.json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
