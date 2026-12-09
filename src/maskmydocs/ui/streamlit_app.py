"""Streamlit review interface for MaskMyDocs.

Run with::

    streamlit run src/maskmydocs/ui/streamlit_app.py
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import streamlit as st

_SRC = Path(__file__).resolve().parents[2]
if str(_SRC) not in sys.path:  # allow running the file directly
    sys.path.insert(0, str(_SRC))

from maskmydocs import MaskMyDocs  # noqa: E402
from maskmydocs.errors import MaskMyDocsError  # noqa: E402
from maskmydocs.models.entities import ENTITY_GROUPS, RedactionStyle  # noqa: E402
from maskmydocs.privacy import audit  # noqa: E402
from maskmydocs.processors.ocr import available_engines  # noqa: E402

_ENTITY_OPTIONS = sorted({entity.value for entity in ENTITY_GROUPS["all"]})

_HOSTED_NOTICE = (
    "This is a public hosted demo: uploaded files are processed on a remote server, "
    "not on your device. Do not upload real sensitive documents. For real files, "
    'install locally with `pip install "maskmydocs[ui]"`.'
)


def _is_hosted() -> bool:
    """True when the UI runs on a shared server (e.g. Streamlit Community Cloud).

    Set ``MASKMYDOCS_HOSTED=1`` or ``0`` to override the automatic detection.
    """
    flag = os.environ.get("MASKMYDOCS_HOSTED", "").strip().lower()
    if flag in {"1", "true", "yes"}:
        return True
    if flag in {"0", "false", "no"}:
        return False
    return os.environ.get("HOSTNAME") == "streamlit" or Path("/mount/src").is_dir()


def _engine(ocr: bool, entities: list[str], min_confidence: str) -> MaskMyDocs:
    return MaskMyDocs(
        ocr=ocr,
        entities=entities or None,
        min_confidence=min_confidence,
        enable_heuristics=True,
        enable_india=True,
    )


def _status_box(result) -> None:
    icons = {"passed": "✅", "failed": "❌", "manual_review": "🟡", "incomplete": "⚠️", "unsupported": "❔"}
    for check in result.verification.checks if result.verification else []:
        st.write(f"{icons.get(check.status, '•')} **{check.name}** — {check.detail}")


def _scan_tab(ocr: bool, entities: list[str], min_confidence: str) -> None:
    st.subheader("Scan, review and redact")
    uploads = st.file_uploader(
        "Drop documents here",
        type=[ext.lstrip(".") for ext in MaskMyDocs.supported_extensions()],
        accept_multiple_files=True,
    )
    if uploads and st.button("Scan documents", type="primary"):
        engine = _engine(ocr, entities, min_confidence)
        scans = {}
        for upload in uploads:
            work = Path(st.session_state.get("workdir", Path.cwd())) / f"input_{upload.name}"
            work.parent.mkdir(parents=True, exist_ok=True)
            work.write_bytes(upload.getvalue())
            try:
                scans[upload.name] = (engine.scan(work), str(work))
            except MaskMyDocsError as exc:
                st.error(f"{upload.name}: {exc}")
        st.session_state["scans"] = scans
        st.session_state["engine"] = engine

    scans = st.session_state.get("scans") or {}
    if not scans:
        where = (
            "Documents are processed on this demo server."
            if _is_hosted()
            else "Documents are processed locally."
        )
        st.info(
            f"{where} Enable OCR in the sidebar for scanned files. "
            "Always review detections before sharing."
        )
        return

    for name, (scan, source) in scans.items():
        with st.expander(f"{name} — {len(scan.detections)} candidate(s)", expanded=True):
            cols = st.columns(4)
            cols[0].metric("Pages", scan.document.page_count)
            cols[1].metric("Detections", len(scan.detections))
            cols[2].metric("Review", scan.review_required)
            cols[3].metric("Readiness", scan.privacy.readiness)
            if scan.warnings:
                for warning in scan.warnings:
                    st.warning(warning)
            if not scan.detections:
                st.caption("No supported entity patterns found. Absence is not proof of safety.")
                continue

            rows = []
            for detection in scan.detections:
                rows.append(
                    {
                        "Redact": True,
                        "Entity": detection.entity_type.value,
                        "Preview": detection.masked_value(),
                        "Page": detection.page,
                        "Confidence": detection.confidence.value,
                        "Review": detection.review_required,
                        "Rule": detection.rule,
                    }
                )
            import pandas as pd

            frame = pd.DataFrame(rows)
            edited = st.data_editor(
                frame,
                hide_index=True,
                use_container_width=True,
                disabled=["Entity", "Preview", "Page", "Confidence", "Review", "Rule"],
                key=f"editor_{name}",
            )
            selected = [
                scan.detections[index]
                for index, keep in enumerate(edited["Redact"].tolist())
                if keep
            ]
            style = st.selectbox(
                "Redaction style",
                [item.value for item in RedactionStyle],
                key=f"style_{name}",
            )
            if st.button(f"Redact {len(selected)} item(s)", key=f"redact_{name}"):
                engine: MaskMyDocs = st.session_state["engine"]
                destination = Path(source).with_name(f"{Path(source).stem}_redacted{Path(source).suffix}")
                try:
                    result = engine.redact(
                        source, destination, detections=selected, style=style
                    )
                except MaskMyDocsError as exc:
                    st.error(str(exc))
                    continue
                st.success(f"Sanitized: {result.output_path}")
                _status_box(result)
                data = Path(result.output_path).read_bytes()
                st.download_button(
                    "Download sanitized document",
                    data=data,
                    file_name=Path(result.output_path).name,
                    mime="application/octet-stream",
                    key=f"download_{name}",
                )
                if result.passport:
                    st.download_button(
                        "Download Privacy Passport (JSON)",
                        data=json.dumps(result.passport.model_dump(mode="json"), indent=2),
                        file_name=f"{Path(result.output_path).stem}.passport.json",
                        mime="application/json",
                        key=f"passport_{name}",
                    )
                    st.session_state["last_passport"] = result.passport
                    st.text(audit.render_markdown_report(result.passport))


def _inspector_tab(ocr: bool, entities: list[str], min_confidence: str) -> None:
    st.subheader("Privacy Risk Inspector")
    upload = st.file_uploader("Inspect a document", key="inspector")
    if upload and st.button("Inspect", type="primary"):
        work = Path(st.session_state.get("workdir", Path.cwd())) / f"inspect_{upload.name}"
        work.parent.mkdir(parents=True, exist_ok=True)
        work.write_bytes(upload.getvalue())
        try:
            risk = _engine(ocr, entities, min_confidence).inspect(work)
        except MaskMyDocsError as exc:
            st.error(str(exc))
            return
        st.session_state["risk"] = risk

    risk = st.session_state.get("risk")
    if not risk:
        return
    colours = {"low": "green", "medium": "orange", "high": "red"}
    st.markdown(f"### Risk level: :{colours[risk.risk_level]}[{risk.risk_level.upper()}]")
    if risk.counts_by_type:
        st.write("**Detected entities**")
        st.dataframe(
            [{"Entity": entity, "Count": count} for entity, count in risk.counts_by_type.items()],
            hide_index=True,
            use_container_width=True,
        )
    if risk.hidden_content:
        st.write("**Hidden content**")
        for finding in risk.hidden_content:
            st.write(f"- `{finding.risk}` {finding.kind}: {finding.detail}")
    if risk.metadata.entries:
        st.write("**Metadata**")
        st.dataframe(
            [
                {"Key": entry.key, "Risk": entry.risk, "Preview": entry.preview}
                for entry in risk.metadata.entries
            ],
            hide_index=True,
            use_container_width=True,
        )
    if risk.qr_codes:
        st.write("**QR / barcodes** (payloads masked)")
        st.dataframe(risk.qr_codes, hide_index=True, use_container_width=True)
    for warning in risk.warnings:
        st.warning(warning)


def _batch_tab(ocr: bool, entities: list[str], min_confidence: str) -> None:
    st.subheader("Batch processing")
    if _is_hosted():
        st.warning(
            "Batch processing reads folders on the machine running the app, so it is "
            "disabled in the hosted demo. Install MaskMyDocs locally to process folders."
        )
        return
    st.caption("Point at a folder on this machine. Originals are never overwritten.")
    folder = st.text_input("Folder path", placeholder=r"C:\Users\me\Documents\scans")
    style = st.selectbox("Style", [item.value for item in RedactionStyle], key="batch_style")
    policy = st.selectbox("Policy", ["(none)"] + [entry["name"] for entry in MaskMyDocs.policies()])
    if st.button("Process folder", type="primary") and folder:
        try:
            result = _engine(ocr, entities, min_confidence).batch(
                folder,
                Path(folder) / "maskmydocs_output",
                entities=entities or None,
                style=style,
                policy=None if policy == "(none)" else policy,
            )
        except MaskMyDocsError as exc:
            st.error(str(exc))
            return
        st.success(f"Processed {result.processed}, failed {result.failures}")
        st.dataframe(
            [
                {
                    "Source": Path(item.source).name,
                    "Status": item.status,
                    "Entities": item.entities,
                    "Verification": item.verification_status,
                    "Error": item.error,
                }
                for item in result.items
            ],
            hide_index=True,
            use_container_width=True,
        )


def _help_tab() -> None:
    st.subheader("How MaskMyDocs works")
    st.markdown(
        """
1. **Extract** text natively, or with local OCR for scanned pages.
2. **Detect** candidates using pattern rules, validators, context and optional local NLP.
3. **Review** each detection. Confidence classes are review hints, not calibrated probabilities.
4. **Redact** with permanent removal, then metadata and hidden content are cleaned.
5. **Verify** the export by re-reading it and checking that values are gone.

**Important limits**

- Automated detection cannot find everything. Always review the output.
- Verification checks the text layer, metadata and known structures; it is not a
  visual guarantee, especially for scans.
- Indian identifiers are format/checksum candidates, not proof of authenticity.
- Original files are never modified.
        """
    )
    if _is_hosted():
        st.caption(
            "You are using the hosted demo: uploads are processed on a remote server. "
            "Run MaskMyDocs locally to keep documents on your own machine."
        )
    else:
        st.caption(
            "Local-first by design: no document ever leaves this machine unless you send it "
            "somewhere."
        )


def main() -> None:
    st.set_page_config(page_title="MaskMyDocs", page_icon="🛡️", layout="wide")
    st.title("🛡️ MaskMyDocs")
    st.caption("Your Documents. Your Privacy. Your Control.")
    hosted = _is_hosted()
    if hosted:
        st.warning(_HOSTED_NOTICE, icon="⚠️")

    import tempfile

    if "workdir" not in st.session_state:
        st.session_state["workdir"] = tempfile.mkdtemp(prefix="maskmydocs_ui_")

    with st.sidebar:
        st.header("Engine")
        ocr = st.checkbox("Enable OCR for scans", value=False)
        engines = available_engines()
        if ocr and "tesseract" not in engines:
            st.warning(
                "No OCR backend found. Install pytesseract and Tesseract: "
                '`pip install "maskmydocs[ocr]"`, then on Windows '
                "`winget install --id UB-Mannheim.TesseractOCR -e` and restart the app."
            )
        entities = st.multiselect(
            "Entities to detect",
            _ENTITY_OPTIONS,
            default=[],
            help="Empty means every supported entity.",
        )
        min_confidence = st.selectbox(
            "Minimum confidence", ["review", "low", "medium", "high"], index=0
        )
        st.divider()
        if hosted:
            st.caption("Hosted demo: files are processed on a remote server.")
        else:
            st.caption("Everything runs locally. Nothing is uploaded.")
        st.caption("MaskMyDocs is advisory: review before sharing.")

    tabs = st.tabs(["Scan & Review", "Risk Inspector", "Batch", "Help"])
    with tabs[0]:
        _scan_tab(ocr, entities, min_confidence)
    with tabs[1]:
        _inspector_tab(ocr, entities, min_confidence)
    with tabs[2]:
        _batch_tab(ocr, entities, min_confidence)
    with tabs[3]:
        _help_tab()


if __name__ == "__main__":
    main()
