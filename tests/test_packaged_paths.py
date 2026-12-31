"""Packaged user data is independent of the read-only application bundle."""
from modules import paths


def test_windows_packaged_data(monkeypatch, tmp_path):
    monkeypatch.setattr(paths.sys, "platform", "win32")
    monkeypatch.setattr(paths.sys, "frozen", True, raising=False)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    assert paths.user_data_dir() == tmp_path / "KAEL"
    assert paths.logs_dir().is_dir()
    assert not (tmp_path / "KAEL" / ".migrated").exists()


def test_windows_missing_localappdata(monkeypatch, tmp_path):
    monkeypatch.setattr(paths.sys, "platform", "win32")
    monkeypatch.setattr(paths.sys, "frozen", True, raising=False)
    monkeypatch.setattr(paths.Path, "home", lambda: tmp_path)
    monkeypatch.delenv("LOCALAPPDATA", raising=False)
    assert paths.user_data_dir() == tmp_path / "AppData" / "Local" / "KAEL"


def test_source_uses_project_root(monkeypatch, tmp_path):
    monkeypatch.setattr(paths, "is_packaged", lambda: False)
    monkeypatch.setattr(paths, "project_root", lambda: tmp_path)
    assert paths.user_data_dir() == tmp_path
