"""Configuration.

config.yaml holds the documented defaults. Changes made in the Settings window are saved to
settings.yaml next to it and layered on top, so config.yaml keeps its comments.
"""
from __future__ import annotations

import copy
import threading
from pathlib import Path
from typing import Any

import yaml

from modules import paths

_lock = threading.Lock()


def settings_path() -> Path:
    return paths.user_data_dir() / "settings.yaml"


def _merge(base: dict, over: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in (over or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


def _read(p: Path) -> dict:
    if not p.exists():
        return {}
    with open(p, "r", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def load_config() -> dict[str, Any]:
    return _merge(_read(paths.config_path()), _read(settings_path()))


def save_settings(patch: dict) -> dict:
    """Merge `patch` into settings.yaml (what the Settings window changes). Returns the new full config."""
    with _lock:
        p = settings_path()
        data = _merge(_read(p), patch)
        tmp = p.with_suffix(".tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            yaml.safe_dump(data, f, allow_unicode=True, sort_keys=False)
        tmp.replace(p)
    return load_config()


def settings_mtime() -> float:
    p = settings_path()
    return p.stat().st_mtime if p.exists() else 0.0
