"""One place for every file path, so the code works from Terminal and inside a packaged .app.

- From Terminal (dev): user data lives in the project folder.
- Packaged .app: user data lives in ~/Library/Application Support/VoiceAssistant/,
  and read-only bundled resources (default config, sounds) come from the bundle.
"""
from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

APP_NAME = "VoiceAssistant"


def is_packaged() -> bool:
    # Briefcase runs the code from inside the .app bundle.
    return bool(getattr(sys, "frozen", False)) or ".app/Contents/" in str(Path(__file__).resolve())


def self_command(*args: str) -> list[str]:
    """Command line that starts this app again with extra arguments (e.g. --settings)."""
    if is_packaged():
        return [sys.executable, *args]  # the app's own launcher binary
    return [sys.executable, str(project_root() / "main.py"), *args]


def project_root() -> Path:
    """Folder holding the code and bundled resources (config.yaml default, assets)."""
    if getattr(sys, "frozen", False) and os.environ.get("RESOURCEPATH"):
        return Path(os.environ["RESOURCEPATH"])  # py2app
    return Path(__file__).resolve().parent.parent


def user_data_dir() -> Path:
    if is_packaged():
        d = Path.home() / "Library" / "Application Support" / APP_NAME
    else:
        d = project_root()
    d.mkdir(parents=True, exist_ok=True)
    return d


def _sub(name: str) -> Path:
    d = user_data_dir() / name
    d.mkdir(parents=True, exist_ok=True)
    return d


def config_path() -> Path:
    p = user_data_dir() / "config.yaml"
    if not p.exists():
        # First launch of the packaged app: copy the default config out of the bundle.
        default = project_root() / "config.yaml"
        if default.exists() and default != p:
            shutil.copy(default, p)
    return p


def logs_dir() -> Path:
    return _sub("logs")


def _bundled_or_user(name: str) -> Path:
    """Inside the .app, voices and models ship read-only in the bundle; use them unless the user
    has added their own copy in Application Support."""
    user = user_data_dir() / name
    bundled = project_root() / name
    if is_packaged() and bundled.is_dir() and not (user.is_dir() and any(user.iterdir())):
        return bundled
    user.mkdir(parents=True, exist_ok=True)
    return user


def models_dir() -> Path:
    return _bundled_or_user("models")


def voices_dir() -> Path:
    return _bundled_or_user("voices")


def debug_audio_dir() -> Path:
    return _sub("debug_audio")


def resource(rel: str) -> Path:
    """Read-only resource shipped with the app (e.g. 'assets/chime.wav')."""
    return project_root() / rel
