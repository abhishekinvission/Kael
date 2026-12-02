"""Call guard: real detection of another app using the mic, then a simulated call end."""
import os, sys, time, certifi
os.environ.setdefault("SSL_CERT_FILE", certifi.where())
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from modules.config import load_config
from modules import engine as eng
cfg = load_config()
t0 = time.time()
a = eng.Assistant(cfg, log=lambda m: print(f"[{time.time()-t0:5.1f}] {m}", flush=True)); a.start()
print("other apps using the mic right now:", eng.other_mic_users())
time.sleep(3)
print(f"call_mode={a.call_mode} state={a.state} mic_stream_open={a.recorder._stream is not None}")
a.announce("Your research is ready.")   # should be held, not spoken
print("held announcements:", len(a._pending))
real = eng.other_mic_users
eng.other_mic_users = lambda: []        # simulate: the call ends
time.sleep(6)
print(f"after call: call_mode={a.call_mode} state={a.state} mic_stream_open={a.recorder._stream is not None} held={len(a._pending)}")
eng.other_mic_users = real
time.sleep(3)
a.stop()
