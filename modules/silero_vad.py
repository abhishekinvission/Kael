# Silero VAD model (models/silero/silero_vad.onnx): Copyright (c) 2020-present Silero Team, MIT License,
# https://github.com/snakers4/silero-vad. The chunking below follows its OnnxWrapper
# (512-sample windows at 16 kHz with 64 samples of context); written for KAEL without PyTorch.
"""Silero voice-activity detection on onnxruntime: tells speech from fans, hum and keyboard noise
better than webrtcvad, so KAEL can stop listening sooner after you finish."""
from __future__ import annotations

from pathlib import Path

import numpy as np

WINDOW, CONTEXT = 512, 64          # at 16 kHz


class SileroVAD:
    def __init__(self, model_path: str | Path, sample_rate: int = 16000):
        import onnxruntime as ort
        if sample_rate != 16000:
            raise ValueError("Silero VAD is used at 16 kHz here")
        opts = ort.SessionOptions()
        opts.inter_op_num_threads = opts.intra_op_num_threads = 1
        opts.log_severity_level = 3
        self.session = ort.InferenceSession(str(model_path), sess_options=opts, providers=["CPUExecutionProvider"])
        self.sr = np.array(sample_rate, dtype=np.int64)
        self.reset()

    def reset(self) -> None:
        self._state = np.zeros((2, 1, 128), dtype=np.float32)
        self._context = np.zeros(CONTEXT, dtype=np.float32)
        self._pending = np.zeros(0, dtype=np.float32)
        self.prob = 0.0

    def feed(self, pcm: bytes | np.ndarray) -> float:
        """Add audio (int16 bytes or float32); returns the latest speech probability (0..1)."""
        x = np.frombuffer(pcm, dtype=np.int16).astype(np.float32) / 32768.0 if isinstance(pcm, bytes) else pcm
        self._pending = np.concatenate([self._pending, x])
        while len(self._pending) >= WINDOW:
            chunk, self._pending = self._pending[:WINDOW], self._pending[WINDOW:]
            inp = np.concatenate([self._context, chunk])[None, :]
            out, self._state = self.session.run(None, {"input": inp, "state": self._state, "sr": self.sr})
            self._context = chunk[-CONTEXT:]
            self.prob = float(out[0][0])
        return self.prob
