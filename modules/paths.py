"""One place for every file path, so the code works from Terminal and inside a packaged .app.

- From Terminal (dev): user data lives in the project folder.
- Packaged Windows builds: user data lives under LocalAppData/KAEL/.
- Packaged .app: user data (your settings, memory, logs) lives in ~/Library/Application Support/KAEL/.
  Defaults always come from the config.yaml inside the app, so an update's new defaults take effect;
  only your own changes (settings.yaml) are kept between versions.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

APP_NAME = "KAEL"
OLD_APP_NAMES = ("VoiceAssistant",)   # data folders of earlier builds, moved over once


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
    if is_packaged() and sys.platform == "win32":
        local = os.environ.get("LOCALAPPDATA")
        base = Path(local) if local and Path(local).is_absolute() else Path.home() / "AppData" / "Local"
        d = base / APP_NAME
    elif is_packaged():
        d = Path.home() / "Library" / "Application Support" / APP_NAME
        d.mkdir(parents=True, exist_ok=True)
        _migrate_old_data(d)
    else:
        d = project_root()
    d.mkdir(parents=True, exist_ok=True)
    return d


def _migrate_old_data(d: Path) -> None:
    """Bring memory, settings and logs over from the "Voice Assistant" builds, once."""
    done = d / ".migrated"
    if done.exists():
        return
    support = d.parent
    for old_name in OLD_APP_NAMES:
        old = support / old_name
        if not old.is_dir():
            continue
        for item in old.iterdir():
            if item.name in (".assistant.lock", "config.yaml"):
                continue   # the lock is per run; old config copies are stale by design
            target = d / item.name
            if target.exists() and item.name == "kael_memory.db" and _memory_is_empty(target):
                target.unlink()
            if not target.exists():
                item.rename(target)
    done.touch()


def _memory_is_empty(db: Path) -> bool:
    import sqlite3
    try:
        with sqlite3.connect(str(db)) as c:
            return not (c.execute("SELECT count(*) FROM facts").fetchone()[0]
                        or c.execute("SELECT count(*) FROM turns").fetchone()[0])
    except Exception:
        return False


def _sub(name: str) -> Path:
    d = user_data_dir() / name
    d.mkdir(parents=True, exist_ok=True)
    return d


def config_path() -> Path:
    """The defaults shipped with this version. Never a copy: copies go stale when the app updates."""
    return project_root() / "config.yaml"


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
