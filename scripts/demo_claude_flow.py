"""Engine path for background Claude tasks with recorded speech instead of the mic."""
import os, sys, subprocess, tempfile, wave, time, certifi
os.environ.setdefault("SSL_CERT_FILE", certifi.where())
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import numpy as np
from modules.config import load_config
from modules.engine import Assistant
from modules.audio import Recording
def synth(v, t):
    f = os.path.join(tempfile.mkdtemp(), "a.wav")
    subprocess.run(["say", "-v", v, "-o", f, "--data-format=LEI16@16000", t], check=True)
    w = wave.open(f); return np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768
cfg = load_config(); cfg["wakeword"]["enabled"] = False
cfg["actions"]["enabled"] = True; cfg["actions"]["permissions"] = {"research": "allow", "ask_claude": "allow"}
t0 = time.time()
a = Assistant(cfg, log=lambda m: print(f"[{time.time()-t0:5.1f}] {m}", flush=True)); a.start()
a.recorder.begin = lambda *x, **k: None
for q in ["What's the latest AI news?", "Ask Claude to write four lines of song lyrics about Mumbai rain."]:
    turns = iter([synth("Samantha", q)])
    a.recorder.collect = lambda: (lambda x: Recording(x, 16000, True, "silence") if x is not None
                                  else Recording(np.zeros(1600, np.float32), 16000, False, "no_speech"))(next(turns, None))
    a.busy.acquire(); a._turn()
deadline = time.time() + 300
while time.time() < deadline and any(t.status == "running" for t in a.tasks): time.sleep(1)
time.sleep(12)  # let the announcements finish speaking
for t in a.tasks:
    print(f"\n== {t.kind}: {t.request} [{t.status}]\nSPOKEN: {t.spoken or t.error}\nFILE: {t.file}")
a.stop()
