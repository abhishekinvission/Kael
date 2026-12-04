"""DhVaani (Hindi / Hinglish voice), run in a helper process with its own Python + PyTorch.

Installed by scripts/setup_dhvaani.sh into ~/Library/Application Support/KAEL/dhvaani/.
If it isn't installed, available() is False and KAEL keeps using the Piper Hindi voice.
"""
from __future__ import annotations

import json
import subprocess
import threading
from pathlib import Path

import numpy as np

DEFAULT_HOME = Path.home() / "Library" / "Application Support" / "KAEL" / "dhvaani"


class DhVaaniVoice:
    def __init__(self, home: str | Path | None = None, steps: int = 8, speed: float = 1.0):
        self.home = Path(home).expanduser() if home else DEFAULT_HOME
        self.steps, self.speed = steps, speed
        self._proc: subprocess.Popen | None = None
        self._lock = threading.Lock()
        self.sr = 24000

    def available(self) -> bool:
        h = self.home
        return all(p.exists() for p in (h / "venv/bin/python", h / "model/model.safetensors", h / "ref.wav", h / "ref.txt"))

    def _start(self) -> None:
        import os
        worker = Path(__file__).with_name("dhvaani_worker.py")
        # The helper has its own Python: never hand it KAEL's (packaged) Python paths.
        env = {k: v for k, v in os.environ.items() if not k.startswith("PYTHON")}
        self._proc = subprocess.Popen([str(self.home / "venv/bin/python"), "-I", str(worker), str(self.home)],
                                      stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=env)
        hello = json.loads(self._proc.stdout.readline() or b'{"error": "DhVaani helper exited"}')
        if not hello.get("ready"):
            self.close()
            raise RuntimeError(hello.get("error", "DhVaani helper did not start"))
        self.sr = int(hello["sr"])

    def warm(self) -> None:
        """Start the helper and load the model in the background (takes a few seconds)."""
        def go():
            try:
                with self._lock:
                    if not self._proc or self._proc.poll() is not None:
                        self._start()
            except Exception:
                pass
        threading.Thread(target=go, daemon=True).start()

    def synthesize(self, text: str, steps: int | None = None) -> tuple[np.ndarray, int]:
        """Return (int16 audio, sample rate)."""
        with self._lock:
            if not self._proc or self._proc.poll() is not None:
                self._start()
            p = self._proc
            p.stdin.write((json.dumps({"text": text, "steps": steps or self.steps, "speed": self.speed}, ensure_ascii=False) + "\n").encode())
            p.stdin.flush()
            head = json.loads(p.stdout.readline() or b'{"error": "DhVaani helper exited"}')
            if "error" in head:
                if p.poll() is not None:
                    self._proc = None
                raise RuntimeError(head["error"])
            raw = p.stdout.read(head["n"] * 4)
        audio = np.frombuffer(raw, dtype=np.float32)
        return (np.clip(audio, -1, 1) * 32767).astype(np.int16), int(head["sr"])

    def close(self) -> None:
        if self._proc and self._proc.poll() is None:
            self._proc.terminate()
        self._proc = None
