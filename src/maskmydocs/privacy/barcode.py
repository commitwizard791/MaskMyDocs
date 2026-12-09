"""Optional QR/barcode inspection (pyzbar + Pillow, fully local)."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

from maskmydocs.models.entities import mask_preview


def available() -> bool:
    try:
        import pyzbar  # noqa: F401

        return True
    except Exception:
        return False


def inspect_barcodes(path: Path) -> tuple[list[dict[str, Any]], list[str]]:
    """Return (findings, warnings). Payloads are never returned in clear text."""
    warnings: list[str] = []
    try:
        from PIL import Image
        from pyzbar.pyzbar import decode
    except Exception:
        return [], [
            "QR/barcode inspection unavailable: install pyzbar (and the libzbar system library)."
        ]
    try:
        with Image.open(path) as image:
            decoded = decode(image.convert("RGB"))
    except Exception as exc:
        return [], [f"QR/barcode inspection failed: {exc}"]

    findings: list[dict[str, Any]] = []
    for item in decoded:
        try:
            payload = item.data.decode("utf-8", "replace")
        except Exception:
            payload = ""
        findings.append(
            {
                "type": getattr(item, "type", "UNKNOWN"),
                "payload_length": len(payload),
                "masked_payload": mask_preview(payload) if payload else "",
                "sha256_prefix": hashlib.sha256(payload.encode("utf-8")).hexdigest()[:12],
                "risk": "warning" if payload else "info",
                "suggestion": "Redact the code or review it manually before sharing.",
            }
        )
    return findings, warnings
