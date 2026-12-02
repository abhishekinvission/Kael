"""Voice Assistant entry point.

  .venv/bin/python main.py             menu-bar app (default)
  .venv/bin/python main.py --cli       Terminal only, prints everything
  .venv/bin/python main.py --settings  open just the Settings window

Say "Hey Jarvis" and then your question, or hold Option+Space while you speak.
"""
from __future__ import annotations

import os
import signal
import sys
import threading

import certifi

# python.org Python ships without root certificates; use certifi's for downloads/API calls.
os.environ.setdefault("SSL_CERT_FILE", certifi.where())

from modules import paths  # noqa: E402
from modules.config import load_config  # noqa: E402


def single_instance() -> bool:
    """Only one assistant may run: two copies would both answer and double the memory use."""
    import fcntl
    global _lock_file
    _lock_file = open(paths.user_data_dir() / ".assistant.lock", "w")
    try:
        fcntl.flock(_lock_file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return True
    except OSError:
        return False


def run_cli() -> int:
    from modules.engine import Assistant
    cfg = load_config()
    print(f"Config: {paths.config_path()}")
    a = Assistant(cfg, log=lambda m: print(m, flush=True))
    a.start()
    if a.state == "error":
        return 1
    print(f"Ready. {a.ready_hint()} and speak. Ctrl+C to quit.", flush=True)
    stop = threading.Event()
    signal.signal(signal.SIGINT, lambda *_: stop.set())
    while not stop.wait(0.5):  # short waits so Ctrl+C is handled promptly
        pass
    a.stop()
    print("\nBye.")
    return 0


def main() -> int:
    args = sys.argv[1:]
    if "--settings" in args:
        from modules.settings_window import run_settings
        return run_settings()
    if not single_instance():
        print("⚠️  The assistant is already running (menu bar or another Terminal window). Quit that one first.")
        return 1
    if "--cli" in args:
        return run_cli()
    from modules.ui import run_menubar
    return run_menubar()


if __name__ == "__main__":
    sys.exit(main())
