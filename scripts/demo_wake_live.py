"""Live wake-word test: voices played through the speakers, heard by the real mic, scored like the app."""
import os, sys, subprocess, threading, time, certifi
os.environ.setdefault("SSL_CERT_FILE", certifi.where())
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from modules.config import load_config
from modules.audio import Recorder
from modules.wakeword import WakeWord
cfg = load_config(); hits = []
r = Recorder(cfg); w = WakeWord(cfg, lambda s: hits.append(s)); r.add_listener(w.feed); r.open(); w.start(); time.sleep(2)
def trial(voice, text):
    n = len(hits); subprocess.run(["say", "-v", voice, text]); time.sleep(1.5); return len(hits) > n
for label, tests in [("Hello Kael (should wake)", [("Aman", "Hello Kael"), ("Rishi", "Hello Kael"), ("Tara", "Hello Kael"),
                     ("Moira", "Hello Kael"), ("Samantha", "Hello, Kael"), ("Daniel", "Hello Kael"), ("Aman", "Hello Kayl"), ("Lekha", "हेलो केल")]),
                    ("Other speech (should NOT wake)", [("Aman", "Hello, how are you doing today?"), ("Rishi", "I bought some kale at the market."),
                     ("Samantha", "Hey Kael, can you hear me?"), ("Daniel", "Hello there, nice to meet you."), ("Tara", "Kal milte hain, theek hai?"),
                     ("Moira", "Call me when you get home.")])]:
    res = [(v, t, trial(v, t)) for v, t in tests]
    print(label); [print(f"   {'WOKE ' if ok else 'quiet'}  {v}: {t}") for v, t, ok in res]
w.stop(); r.close()
