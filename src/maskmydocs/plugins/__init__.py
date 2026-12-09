"""Plugin loading for community detectors.

Two mechanisms are supported:

1. Python entry points in the ``maskmydocs.detectors`` group. Any installed
   package can advertise detector instances.
2. Local plugin files/directories passed explicitly (or via
   ``MASKMYDOCS_PLUGIN_PATH``). A plugin module may expose ``get_detectors()`` or
   a ``DETECTORS`` list.

Plugins are executed in-process. Only install plugins you trust.
"""

from __future__ import annotations

import importlib
import importlib.util
import os
import sys
from pathlib import Path

from maskmydocs.detectors.base import BaseDetector
from maskmydocs.errors import DetectionError

ENTRY_POINT_GROUP = "maskmydocs.detectors"


def _coerce_detectors(candidate: object, source: str) -> list[BaseDetector]:
    if isinstance(candidate, BaseDetector):
        return [candidate]
    if isinstance(candidate, (list, tuple)):
        detectors = []
        for item in candidate:
            if not isinstance(item, BaseDetector):
                raise DetectionError(
                    f"Plugin {source} returned {type(item).__name__}, expected BaseDetector"
                )
            detectors.append(item)
        return detectors
    if callable(candidate):
        return _coerce_detectors(candidate(), source)
    raise DetectionError(f"Plugin {source} did not expose detectors")


def load_entry_point_detectors() -> list[BaseDetector]:
    detectors: list[BaseDetector] = []
    try:
        from importlib.metadata import entry_points

        entries = entry_points()
        selected = (
            entries.select(group=ENTRY_POINT_GROUP)
            if hasattr(entries, "select")
            else entries.get(ENTRY_POINT_GROUP, [])  # type: ignore[attr-defined]
        )
        for entry in selected:
            try:
                loaded = entry.load()
            except Exception as exc:  # pragma: no cover - third-party code
                raise DetectionError(f"Could not load plugin {entry.name}: {exc}") from exc
            detectors.extend(_coerce_detectors(loaded, entry.name))
    except DetectionError:
        raise
    except Exception:
        return detectors
    return detectors


def load_plugin_path(path: str | Path) -> list[BaseDetector]:
    """Load detectors from a ``.py`` file or a directory of ``.py`` files."""
    candidate = Path(path)
    if not candidate.exists():
        raise DetectionError(f"Plugin path not found: {candidate}")
    files = (
        sorted(item for item in candidate.glob("*.py") if not item.name.startswith("_"))
        if candidate.is_dir()
        else [candidate]
    )
    detectors: list[BaseDetector] = []
    for file in files:
        module_name = f"maskmydocs_plugin_{file.stem}"
        spec = importlib.util.spec_from_file_location(module_name, file)
        if spec is None or spec.loader is None:
            raise DetectionError(f"Could not import plugin {file}")
        module = importlib.util.module_from_spec(spec)
        sys.modules[module_name] = module
        try:
            spec.loader.exec_module(module)
        except Exception as exc:
            raise DetectionError(f"Plugin {file} failed to import: {exc}") from exc
        if hasattr(module, "get_detectors"):
            detectors.extend(_coerce_detectors(module.get_detectors(), str(file)))
        elif hasattr(module, "DETECTORS"):
            detectors.extend(_coerce_detectors(module.DETECTORS, str(file)))
        else:
            raise DetectionError(
                f"Plugin {file} must define get_detectors() or DETECTORS"
            )
    return detectors


def default_plugin_paths() -> list[Path]:
    raw = os.environ.get("MASKMYDOCS_PLUGIN_PATH", "")
    return [Path(part) for part in raw.split(os.pathsep) if part.strip()]


def load_detectors(paths: list[str | Path] | None = None) -> list[BaseDetector]:
    detectors = load_entry_point_detectors()
    for path in list(paths or []) + default_plugin_paths():
        detectors.extend(load_plugin_path(path))
    return detectors


__all__ = ["ENTRY_POINT_GROUP", "load_detectors", "load_entry_point_detectors", "load_plugin_path"]
