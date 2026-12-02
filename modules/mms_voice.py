"""Meta MMS voices (Tamil, Punjabi), exported to ONNX so they run on onnxruntime without PyTorch.

Source models: facebook/mms-tts-tam and facebook/mms-tts-pan (CC-BY-NC 4.0: personal, non-commercial use).
Checked 2 Dec 2026: Punjabi median pitch 142 Hz; Tamil 162 Hz, approved by ear as male.
"""
from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path

import numpy as np


class MMSVoice:
    def __init__(self, folder: Path):
        import onnxruntime as ort
        meta = json.loads((folder / "tokens.json").read_text(encoding="utf-8"))
        self.vocab: dict = meta["vocab"]
        self.add_blank = bool(meta.get("add_blank", True))
        self.lower = bool(meta.get("lower", False))
        self.pad_id = int(meta.get("pad_id", 0))
        self.sample_rate = int(meta.get("sampling_rate", 16000))
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = 4
        self.session = ort.InferenceSession(str(folder / "model.onnx"), opts, providers=["CPUExecutionProvider"])

    def ids(self, text: str) -> list[int]:
        """Same steps as the Hugging Face VitsTokenizer: lowercase (if set), keep known characters,
        then put the pad (blank) token between every character."""
        t = unicodedata.normalize("NFC", text)
        if self.lower:
            t = t.lower()
        t = re.sub(r"\s+", " ", t).strip()
        chars = [self.vocab[c] for c in t if c in self.vocab]
        if not self.add_blank:
            return chars
        out = [self.pad_id] * (len(chars) * 2 + 1)
        out[1::2] = chars
        return out

    def synthesize(self, text: str) -> tuple[np.ndarray, int]:
        ids = self.ids(text)
        if len(ids) < 3:
            return np.zeros(0, dtype=np.int16), self.sample_rate
        wav = self.session.run(None, {"input_ids": np.array([ids], dtype=np.int64)})[0][0]
        return (np.clip(wav, -1, 1) * 32767).astype(np.int16), self.sample_rate
