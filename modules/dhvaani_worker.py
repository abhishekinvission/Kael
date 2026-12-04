"""Helper process for the DhVaani voice (Hindi / Hinglish). Runs in DhVaani's own Python environment.

Started by modules/dhvaani_voice.py as:  <dhvaani venv python> dhvaani_worker.py <dhvaani home>
Protocol: one JSON request per line on stdin, {"text": "...", "steps": 8};
reply on stdout: one JSON line {"n": <samples>, "sr": <rate>} then n float32 samples,
or {"error": "..."}. Audio stays in memory: nothing is written to disk.
This file imports nothing from KAEL, so it works with any Python that has DhVaani's packages.
"""
import json
import os
import sys
import warnings

HOME = sys.argv[1]
os.environ.setdefault("HF_HOME", os.path.join(HOME, "hf"))
os.environ.setdefault("HF_HUB_OFFLINE", "1")              # offline after setup
os.environ.setdefault("TQDM_DISABLE", "1")
os.environ.setdefault("PYTORCH_ENABLE_MPS_FALLBACK", "1")
warnings.filterwarnings("ignore")

out = os.fdopen(os.dup(1), "wb")                          # replies go here...
os.dup2(2, 1)                                             # ...and any library print() goes to stderr

import logging                                            # noqa: E402
logging.disable(logging.WARNING)
import numpy as np                                        # noqa: E402
import soundfile as sf                                    # noqa: E402
import torch                                              # noqa: E402
import torchaudio                                         # noqa: E402

_captured = {}


def _load(path, *a, **k):
    x, sr = sf.read(path, dtype="float32", always_2d=True)
    return torch.from_numpy(x.T.copy()), sr


def _save(path, wav, sample_rate=24000, **k):            # keep the result in memory instead of a file
    _captured["audio"] = wav.squeeze(0).detach().cpu().numpy().astype(np.float32)


torchaudio.load = _load
torchaudio.save = _save

sys.path.insert(0, os.path.join(HOME, "model"))
from dhvaani import DhVaani                               # noqa: E402

device = os.environ.get("DHVAANI_DEVICE") or ("mps" if torch.backends.mps.is_available() else "cpu")
tts = DhVaani(model_dir=os.path.join(HOME, "model"), device=device)
REF_WAV = os.path.join(HOME, "ref.wav")
REF_TEXT = open(os.path.join(HOME, "ref.txt"), encoding="utf-8").read().strip()


def reply(obj, audio=None):
    out.write((json.dumps(obj) + "\n").encode())
    if audio is not None:
        out.write(audio.tobytes())
    out.flush()


if device == "mps":
    torch.mps.empty_cache()
_captured.clear()                                         # warm-up: the first synthesis is the slowest
tts.synthesize("नमस्ते।", REF_WAV, REF_TEXT, out_path="memory", num_step=4)
reply({"ready": True, "sr": tts.sampling_rate, "device": device})
for line in sys.stdin:
    try:
        req = json.loads(line)
        _captured.clear()
        tts.synthesize(req["text"], REF_WAV, REF_TEXT, out_path="memory",
                       num_step=int(req.get("steps", 8)), speed=float(req.get("speed", 1.0)))
        audio = _captured.get("audio", np.zeros(0, np.float32))
        if device == "mps":
            torch.mps.empty_cache()                       # give cached GPU memory back between sentences
        reply({"n": int(len(audio)), "sr": tts.sampling_rate}, audio)
    except Exception as e:
        reply({"error": f"{type(e).__name__}: {e}"})
