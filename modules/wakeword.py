"""Wake word detection with openWakeWord (default: KAEL's own "Hello Kael" model, trained with scripts/train_wakeword.py).

To use your own wake word later, train an openWakeWord .onnx model and set `wakeword.model`
in config.yaml to its file path. Models are kept in the app's models/openwakeword folder.
Runs on the CPU with ONNX Runtime, about 3-6% of one core while listening.
"""
from __future__ import annotations

import queue
import threading
import time
from pathlib import Path
from typing import Callable

import numpy as np

from modules import paths

CHUNK = 1280  # openWakeWord works on 80 ms chunks of 16 kHz audio


def _model_dir() -> Path:
    return paths.models_dir() / "openwakeword"


def ensure_models(model: str) -> Path:
    """Return the .onnx path for `model` (a pretrained name or a file path), downloading
    the pretrained files from the openWakeWord GitHub release once if needed."""
    p = Path(model).expanduser()
    if p.suffix == ".onnx" and not p.is_absolute():
        p = paths.project_root() / p          # e.g. assets/wakeword/hello_kael.onnx, also inside the .app
    if p.suffix == ".onnx" and p.exists():
        path = p
    else:
        path = _model_dir() / f"{model}.onnx"
    needed = [path, _model_dir() / "melspectrogram.onnx", _model_dir() / "embedding_model.onnx"]
    if not all(f.exists() for f in needed):
        if p.suffix == ".onnx":
            missing = ", ".join(str(f) for f in needed if not f.exists())
            raise FileNotFoundError(f"Wake word files missing: {missing}. Run scripts/download_voices.sh")
        import openwakeword.utils
        print(f"Downloading wake word model {model} (one time)…", flush=True)
        openwakeword.utils.download_models([model], str(_model_dir()))
    return path


class WakeWord:
    def __init__(self, cfg: dict, on_wake: Callable[[float], None]):
        w = cfg["wakeword"]
        self.threshold = float(w.get("threshold", 0.5))
        self.cooldown = float(w.get("cooldown_s", 2.0))
        self.patience = int(w.get("patience", 2))   # score must stay high for this many 80 ms steps
        self._run_len = 0
        self.on_wake = on_wake
        from openwakeword.model import Model
        model_path = ensure_models(w["model"])
        d = _model_dir()
        self.model = Model(wakeword_models=[str(model_path)], inference_framework="onnx",
                           melspec_model_path=str(d / "melspectrogram.onnx"),
                           embedding_model_path=str(d / "embedding_model.onnx"))
        self.name = next(iter(self.model.models))
        self.frames: queue.Queue[bytes] = queue.Queue(maxsize=200)
        self.paused = threading.Event()
        self._stop = threading.Event()
        self._last_fire = 0.0
        self._thread = threading.Thread(target=self._run, daemon=True, name="wakeword")

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def pause(self) -> None:
        """Ignore audio (while recording, thinking or speaking)."""
        self.paused.set()

    def resume(self) -> None:
        self.model.reset()  # forget audio heard before, so a finished question can't re-trigger
        with self.frames.mutex:
            self.frames.queue.clear()
        self.paused.clear()

    def feed(self, pcm: bytes) -> None:
        """Called from the audio thread with 16-bit mono frames."""
        if not self.paused.is_set():
            try:
                self.frames.put_nowait(pcm)
            except queue.Full:
                pass  # we're behind; dropping a little audio is better than lagging

    def _run(self) -> None:
        buf = np.zeros(0, dtype=np.int16)
        while not self._stop.is_set():
            try:
                pcm = self.frames.get(timeout=0.2)
            except queue.Empty:
                continue
            if self.paused.is_set():
                buf = buf[:0]
                continue
            buf = np.concatenate([buf, np.frombuffer(pcm, dtype=np.int16)])
            while len(buf) >= CHUNK:
                chunk, buf = buf[:CHUNK], buf[CHUNK:]
                score = float(self.model.predict(chunk)[self.name])
                now = time.monotonic()
                self._run_len = self._run_len + 1 if score >= self.threshold else 0
                if self._run_len >= self.patience and now - self._last_fire > self.cooldown:
                    self._last_fire = now
                    self._run_len = 0
                    buf = buf[:0]
                    self.on_wake(score)
