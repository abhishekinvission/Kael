"""Per-voice hit rate (unseen voices) and sound-alike false wakes, streamed like the app."""
import os, sys, random
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import train_wakeword as tw
from eval_wakeword_stream import model, events
th, pat = float(sys.argv[1]), int(sys.argv[2])
m = model(); pad = lambda a: np.concatenate([np.zeros(8000, np.float32), a, np.zeros(16000, np.float32)])
print(f"threshold {th}, {pat} steps in a row")
for v in tw.MAC_TEST:
    hits = sum(events(m, pad(tw.trim(tw.say(v, t, r))), th, pat) > 0 for t in tw.EN_TEXTS for r in (160, 210))
    print(f"  {v:24s} {hits}/10 'Hello Kael'")
near = ["Hello.", "Hello Kyle.", "Hello Carl.", "Hello Kate.", "Hello there.", "Kale.", "Hello Kayla.", "Yellow kale.",
        "Hello Kevin.", "Hello, can I help you?", "Hey Kael.", "Kael, what time is it?"]
fa = {}
for t in near:
    fa[t] = sum(events(m, pad(tw.trim(tw.say(v, t, 185))), th, pat) > 0 for v in tw.MAC_TEST)
print("  sound-alikes (out of 12 unseen voices each):", fa)
