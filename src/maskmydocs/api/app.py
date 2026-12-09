"""FastAPI service exposing the SDK over HTTP.

The service is intended for local or self-hosted use. It stores uploads in a
short-lived temporary directory, never logs document contents, and deletes
artifacts after download or TTL expiry.
"""

from __future__ import annotations

import shutil
import tempfile
import time
import uuid
from pathlib import Path

from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, UploadFile
from fastapi.responses import FileResponse, JSONResponse

from maskmydocs import __version__
from maskmydocs.config import Settings
from maskmydocs.core.pipeline import MaskMyDocs
from maskmydocs.detectors.custom import load_rules
from maskmydocs.errors import MaskMyDocsError
from maskmydocs.models.entities import RedactionStyle
from maskmydocs.models.policy import Policy
from maskmydocs.privacy import audit
from maskmydocs.privacy.policies import get_policy, list_policies
from maskmydocs.processors import SUPPORTED_EXTENSIONS
from maskmydocs.processors.ocr import available_engines

_JOB_TTL_SECONDS = 600


def _split(value: str | None) -> list[str] | None:
    if not value:
        return None
    items = [item.strip() for item in value.split(",") if item.strip()]
    return items or None


def create_app(engine: MaskMyDocs | None = None, settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    engine = engine or MaskMyDocs(**settings.engine_kwargs())
    app = FastAPI(
        title="MaskMyDocs API",
        version=__version__,
        description=(
            "Local-first PII scanning, redaction and verification. "
            "Responses never contain original sensitive values."
        ),
    )
    app.state.engine = engine
    app.state.settings = settings
    app.state.workspace = Path(tempfile.mkdtemp(prefix="maskmydocs_api_"))
    app.state.jobs: dict[str, tuple[Path, float]] = {}

    def require_api_key(x_api_key: str | None = Header(default=None)) -> None:
        if not settings.api_key:
            return
        if x_api_key != settings.api_key:
            raise HTTPException(status_code=401, detail="Invalid or missing API key")

    def _save(upload: UploadFile) -> Path:
        filename = Path(upload.filename or "document").name
        if not filename or filename.startswith("."):
            filename = "document"
        target_dir = app.state.workspace / uuid.uuid4().hex
        target_dir.mkdir(parents=True, exist_ok=True)
        destination = target_dir / filename
        with destination.open("wb") as handle:
            shutil.copyfileobj(upload.file, handle, length=1024 * 1024)
        return destination

    def _cleanup() -> None:
        now = time.monotonic()
        for token, (path, expires) in list(app.state.jobs.items()):
            if expires < now:
                app.state.jobs.pop(token, None)
                shutil.rmtree(path.parent, ignore_errors=True)

    @app.get("/health")
    def health() -> dict:
        return {
            "status": "ok",
            "version": __version__,
            "ocr_engines": available_engines(),
            "formats": sorted(SUPPORTED_EXTENSIONS),
            "local_only": settings.local_only,
        }

    @app.post("/api/v1/scan", dependencies=[Depends(require_api_key)])
    def scan_document(
        file: UploadFile = File(...),
        entities: str | None = Form(default=None),
        ocr: bool = Form(default=False),
    ) -> JSONResponse:
        _cleanup()
        source = _save(file)
        try:
            result = app.state.engine.scan(source, entities=_split(entities))
            return JSONResponse(result.to_public_dict())
        except (MaskMyDocsError, ValueError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        finally:
            shutil.rmtree(source.parent, ignore_errors=True)

    @app.post("/api/v1/redact", dependencies=[Depends(require_api_key)])
    def redact_document(
        file: UploadFile = File(...),
        entities: str | None = Form(default=None),
        style: str = Form(default="black_box"),
        policy: str | None = Form(default=None),
        verify: bool = Form(default=True),
        include_passport: bool = Form(default=True),
    ) -> JSONResponse:
        _cleanup()
        source = _save(file)
        try:
            policy_obj: Policy | None = get_policy(policy) if policy else None
            destination = source.with_name(f"{source.stem}_redacted{source.suffix}")
            result = app.state.engine.redact(
                source,
                destination,
                entities=_split(entities),
                style=RedactionStyle(style.lower()),
                policy=policy_obj,
                verify=verify,
            )
        except (MaskMyDocsError, ValueError) as exc:
            shutil.rmtree(source.parent, ignore_errors=True)
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        token = uuid.uuid4().hex
        app.state.jobs[token] = (destination, time.monotonic() + _JOB_TTL_SECONDS)
        payload = result.to_public_dict()
        payload["download_token"] = token
        payload["download_url"] = f"/api/v1/download/{token}"
        if not include_passport:
            payload["passport"] = None
        return JSONResponse(payload)

    @app.get("/api/v1/download/{token}", dependencies=[Depends(require_api_key)])
    def download(token: str) -> FileResponse:
        _cleanup()
        entry = app.state.jobs.pop(token, None)
        if entry is None:
            raise HTTPException(status_code=404, detail="Download expired or unknown")
        path, _ = entry
        if not path.exists():
            raise HTTPException(status_code=404, detail="Artifact no longer exists")
        return FileResponse(
            path,
            filename=path.name,
            background=None,
            headers={"Cache-Control": "no-store"},
        )

    @app.post("/api/v1/verify", dependencies=[Depends(require_api_key)])
    def verify_document(
        file: UploadFile = File(...),
        source: UploadFile | None = File(default=None),
        entities: str | None = Form(default=None),
    ) -> JSONResponse:
        _cleanup()
        output = _save(file)
        source_path: Path | None = None
        try:
            if source is not None:
                source_path = _save(source)
            report = (
                app.state.engine.verify(output, source_path, entities=_split(entities))
                if source_path
                else app.state.engine.verify(output)
            )
            return JSONResponse(report.model_dump(mode="json"))
        except (MaskMyDocsError, ValueError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        finally:
            shutil.rmtree(output.parent, ignore_errors=True)
            if source_path is not None:
                shutil.rmtree(source_path.parent, ignore_errors=True)

    @app.post("/api/v1/report", dependencies=[Depends(require_api_key)])
    def report_document(
        file: UploadFile = File(...),
        entities: str | None = Form(default=None),
    ) -> JSONResponse:
        _cleanup()
        source = _save(file)
        try:
            scan_result = app.state.engine.scan(source, entities=_split(entities))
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
            return JSONResponse(passport.model_dump(mode="json"))
        except (MaskMyDocsError, ValueError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        finally:
            shutil.rmtree(source.parent, ignore_errors=True)

    @app.get("/api/v1/policies")
    def list_policy_definitions() -> dict:
        return {
            "policies": [
                {
                    "name": policy.name,
                    "description": policy.description,
                    "default_action": policy.default_action.value,
                    "rules": len(policy.rules),
                }
                for policy in sorted(list_policies().values(), key=lambda item: item.name)
            ]
        }

    @app.get("/api/v1/formats")
    def formats() -> dict:
        return {"formats": sorted(SUPPORTED_EXTENSIONS)}

    @app.post("/api/v1/rules/validate", dependencies=[Depends(require_api_key)])
    def validate_rules(file: UploadFile = File(...)) -> JSONResponse:
        path = _save(file)
        try:
            rules = load_rules(path)
            return JSONResponse(
                {"rules": len(rules), "names": [rule.name for rule in rules]}
            )
        except MaskMyDocsError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        finally:
            shutil.rmtree(path.parent, ignore_errors=True)

    @app.on_event("shutdown")
    def shutdown() -> None:  # pragma: no cover - lifecycle
        shutil.rmtree(app.state.workspace, ignore_errors=True)

    return app


app = create_app()
