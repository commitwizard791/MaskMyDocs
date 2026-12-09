"""Locating the tesseract executable outside PATH."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

from maskmydocs.processors import ocr


def _fake_exe(folder: Path, name: str = "tesseract.exe") -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    exe = folder / name
    exe.write_bytes(b"")
    return exe


def test_windows_candidates_include_program_files_and_local_installs():
    env = {
        "ProgramFiles": r"D:\Apps",
        "LOCALAPPDATA": r"C:\Users\me\AppData\Local",
        "USERPROFILE": r"C:\Users\me",
    }
    paths = [str(p) for p in ocr.tesseract_candidate_paths("win32", env)]
    assert str(Path(r"D:\Apps") / "Tesseract-OCR" / "tesseract.exe") in paths
    assert str(Path(r"C:\Program Files") / "Tesseract-OCR" / "tesseract.exe") in paths
    assert (
        str(Path(r"C:\Users\me\AppData\Local") / "Programs" / "Tesseract-OCR" / "tesseract.exe")
        in paths
    )
    assert len(paths) == len(set(paths))


def test_macos_candidates_include_homebrew():
    paths = ocr.tesseract_candidate_paths("darwin", {})
    assert Path("/opt/homebrew/bin/tesseract") in paths


def test_env_override_wins(tmp_path, monkeypatch):
    exe = _fake_exe(tmp_path / "custom")
    monkeypatch.setenv(ocr.TESSERACT_ENV_VAR, str(exe))
    monkeypatch.setattr(ocr.shutil, "which", lambda name: "/somewhere/else/tesseract")
    assert ocr.find_tesseract() == str(exe)


def test_found_in_install_folder_when_not_on_path(tmp_path, monkeypatch):
    exe = _fake_exe(tmp_path / "Tesseract-OCR")
    monkeypatch.delenv(ocr.TESSERACT_ENV_VAR, raising=False)
    monkeypatch.setattr(ocr.shutil, "which", lambda name: None)
    monkeypatch.setattr(ocr, "tesseract_candidate_paths", lambda: [tmp_path / "missing", exe])
    assert ocr.find_tesseract() == str(exe)
    assert ocr.binary_present()


def test_not_found_anywhere(tmp_path, monkeypatch):
    monkeypatch.delenv(ocr.TESSERACT_ENV_VAR, raising=False)
    monkeypatch.setattr(ocr.shutil, "which", lambda name: None)
    monkeypatch.setattr(ocr, "tesseract_candidate_paths", lambda: [tmp_path / "missing"])
    assert ocr.find_tesseract() is None


def test_configure_points_pytesseract_at_found_binary(tmp_path, monkeypatch):
    exe = _fake_exe(tmp_path / "Tesseract-OCR")
    monkeypatch.setattr(ocr, "find_tesseract", lambda: str(exe))
    fake = SimpleNamespace(pytesseract=SimpleNamespace(tesseract_cmd="tesseract"))
    ocr._configure_pytesseract(fake)
    assert fake.pytesseract.tesseract_cmd == str(exe)


def test_configure_keeps_explicit_user_setting(tmp_path, monkeypatch):
    mine = _fake_exe(tmp_path / "mine")
    other = _fake_exe(tmp_path / "other")
    monkeypatch.setattr(ocr, "find_tesseract", lambda: str(other))
    fake = SimpleNamespace(pytesseract=SimpleNamespace(tesseract_cmd=str(mine)))
    ocr._configure_pytesseract(fake)
    assert fake.pytesseract.tesseract_cmd == str(mine)
