"""Open at Login via a per-user LaunchAgent.

Chosen over SMAppService because SMAppService expects a properly signed app, and this app is
only ad-hoc signed. The agent runs `open -g -a "<app>"` at login, so macOS launches the app the
normal way (its own permissions apply) without bringing it to the front.
macOS shows a one-time "Background Items Added" notice when this is turned on.
"""
from __future__ import annotations

import plistlib
import sys
from pathlib import Path

LABEL = "local.voiceassistant.login"
PLIST = Path.home() / "Library" / "LaunchAgents" / f"{LABEL}.plist"


def app_bundle_path() -> Path | None:
    """Path of the running .app, or None when running from Terminal."""
    exe = Path(sys.executable).resolve()
    for parent in exe.parents:
        if parent.suffix == ".app":
            return parent
    return None


def is_enabled() -> bool:
    return PLIST.exists()


def enable(app: Path | None = None) -> bool:
    app = app or app_bundle_path()
    if app is None:
        return False
    PLIST.parent.mkdir(parents=True, exist_ok=True)
    with open(PLIST, "wb") as f:
        plistlib.dump({
            "Label": LABEL,
            "ProgramArguments": ["/usr/bin/open", "-g", "-a", str(app)],
            "RunAtLoad": True,
            "ProcessType": "Interactive",
        }, f)
    return True


def disable() -> None:
    PLIST.unlink(missing_ok=True)
