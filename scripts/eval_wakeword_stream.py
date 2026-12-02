"""Realistic wake-word test: stream audio through openWakeWord exactly like the app does (80 ms steps),
count wake events (score >= threshold for `patience` steps in a row, then a 2 s cooldown)."""
import os, sys, glob
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.argv = sys.argv[:1] + sys.argv[1:]
import train_wakeword as tw  # noqa: E402  (scripts/ is on the path via -m or cwd)
from openwakeword.model import Model

ROOT = tw.ROOT; D = os.path.join(ROOT, "models", "openwakeword")
def model():
    return Model(wakeword_models=[os.path.join(ROOT, "assets", "wakeword", "hello_kael.onnx")], inference_framework="onnx",
                 melspec_model_path=os.path.join(D, "melspectrogram.onnx"), embedding_model_path=os.path.join(D, "embedding_model.onnx"))

def events(m, audio, th, patience):
    m.reset(); x = (np.clip(audio, -1, 1) * 32767).astype(np.int16); run = 0; last = -1e9; n = 0
    for i in range(0, len(x) - 1280, 1280):
        s = list(m.predict(x[i:i + 1280]).values())[0]
        run = run + 1 if s >= th else 0
        t = i / 16000
        if run >= patience and t - last > 2.0:
            n += 1; last = t; run = 0
    return n

if __name__ == "__main__":
    m = model()
    neg = np.concatenate([tw.read_flac(f) for f in tw.libri_files("test")])
    hours = len(neg) / 16000 / 3600
    pos = np.load(os.path.join(tw.T, "pos_test.npy"))
    for th, pat in [(0.5, 1), (0.5, 2), (0.7, 2), (0.5, 3)]:
        fp = events(m, neg, th, pat)
        hit = sum(events(m, np.concatenate([np.zeros(8000, np.float32), p, np.zeros(16000, np.float32)]), th, pat) > 0 for p in pos)
        print(f"threshold {th}, {pat} steps in a row: wakes on {hit / len(pos):.0%} of unseen voices; "
              f"{fp} false wakes in {hours:.2f} h of continuous speech = {fp / hours:.1f} per hour")
