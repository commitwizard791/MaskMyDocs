"""CLI behaviour, JSON output and exit codes."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

from typer.testing import CliRunner

from maskmydocs.cli.main import app

runner = CliRunner()


def test_cli_version_option_and_command():
    from maskmydocs import __version__

    for args in (["--version"], ["version"]):
        result = runner.invoke(app, args)
        assert result.exit_code == 0, result.stdout + result.stderr
        assert f"MaskMyDocs {__version__}" in result.stdout


def test_cli_scan_json(sample_pdf, pii):
    result = runner.invoke(app, ["scan", str(sample_pdf), "--json"])
    assert result.exit_code == 0, result.stdout + result.stderr
    payload = json.loads(result.stdout)
    assert payload["counts_by_type"]["EMAIL"] == 1
    assert pii["email"] not in result.stdout


def test_cli_redact_and_verify(sample_pdf, tmp_path, pii):
    output = tmp_path / "clean.pdf"
    passport = tmp_path / "passport.json"
    report = tmp_path / "report.md"
    result = runner.invoke(
        app,
        [
            "redact",
            str(sample_pdf),
            "-o",
            str(output),
            "--passport",
            str(passport),
            "--report",
            str(report),
        ],
    )
    assert result.exit_code == 0, result.stdout + result.stderr
    assert output.exists()
    assert "passed" in result.stdout
    assert pii["email"] not in passport.read_text(encoding="utf-8")
    assert "# Privacy Passport" in report.read_text(encoding="utf-8")

    verify_result = runner.invoke(
        app, ["verify", str(output), "--source", str(sample_pdf), "--json"]
    )
    assert verify_result.exit_code == 0
    assert json.loads(verify_result.stdout)["status"] == "passed"


def test_cli_verify_fails_on_original(sample_pdf):
    result = runner.invoke(app, ["verify", str(sample_pdf), "--source", str(sample_pdf)])
    assert result.exit_code == 1
    assert "failed" in result.stdout


def test_cli_refuses_to_overwrite(sample_pdf):
    result = runner.invoke(app, ["redact", str(sample_pdf), "-o", str(sample_pdf)])
    assert result.exit_code == 2


def test_cli_inspect_fail_on(sample_pdf):
    result = runner.invoke(app, ["inspect", str(sample_pdf), "--fail-on", "high"])
    assert result.exit_code == 1


def test_cli_batch_and_report(tmp_path, sample_text):
    folder = tmp_path / "docs"
    folder.mkdir()
    shutil.copy(sample_text, folder / "notes.txt")
    summary = tmp_path / "summary.json"
    result = runner.invoke(app, ["batch", str(folder), "--report", str(summary)])
    assert result.exit_code == 0, result.stdout + result.stderr
    payload = json.loads(summary.read_text(encoding="utf-8"))
    assert payload["processed"] == 1

    report = runner.invoke(app, ["report", str(sample_text), "--json"])
    assert report.exit_code == 0
    assert json.loads(report.stdout)["entities_detected"] > 0


def test_cli_rules_and_policies():
    path = Path(__file__).resolve().parents[2] / "src/maskmydocs/data/custom_rules.example.yaml"
    result = runner.invoke(app, ["rules", str(path), "--json"])
    assert result.exit_code == 0
    assert json.loads(result.stdout)["rules"] >= 3

    policies = runner.invoke(app, ["policies", "--json"])
    assert policies.exit_code == 0
    names = {entry["name"] for entry in json.loads(policies.stdout)}
    assert "resume_sharing" in names

    version = runner.invoke(app, ["version"])
    assert version.exit_code == 0
    assert "MaskMyDocs" in version.stdout

    formats = runner.invoke(app, ["formats"])
    assert ".pdf" in formats.stdout
