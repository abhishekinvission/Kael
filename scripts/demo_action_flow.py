"""Full engine path for actions with recorded speech instead of the mic: allow -> done, ask -> 'no' -> cancelled."""
import os, sys, subprocess, tempfile, wave, time, certifi
os.environ.setdefault("SSL_CERT_FILE", certifi.where())
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import numpy as np
from modules.config import load_config
from modules.engine import Assistant
from modules.audio import Recording
def synth(v, t):
    d = tempfile.mkdtemp(); f = os.path.join(d, "a.wav")
    subprocess.run(["say", "-v", v, "-o", f, "--data-format=LEI16@16000", t], check=True)
    w = wave.open(f); return np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768
turns = iter([synth("Samantha", "Open Calculator"), synth("Samantha", "Lock my screen"), synth("Samantha", "No, don't.")])
cfg = load_config(); cfg["wakeword"]["enabled"] = False; cfg["actions"]["enabled"] = True
cfg["conversation"]["enabled"] = True
t0 = time.time()
a = Assistant(cfg, log=lambda m: print(f"[{time.time()-t0:5.1f}] {m}", flush=True)); a.start()
a.recorder.begin = lambda *x, **k: None
def collect():
    x = next(turns, None)
    return Recording(x, 16000, True, "silence") if x is not None else Recording(np.zeros(1600, np.float32), 16000, False, "no_speech")
a.recorder.collect = collect
a.busy.acquire(); a._turn(); a.stop()
os.system("osascript -e 'tell application \"Calculator\" to quit'")
