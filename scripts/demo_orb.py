"""Shows the orb cycling through its states with a simulated voice level (for screenshots and recordings).
usage: .venv/bin/python scripts/demo_orb.py [seconds] [state]"""
import math, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import AppKit
from Foundation import NSTimer
from modules.orb import OrbOverlay

secs = float(sys.argv[1]) if len(sys.argv) > 1 else 20
fixed = sys.argv[2] if len(sys.argv) > 2 else None
app = AppKit.NSApplication.sharedApplication()
app.setActivationPolicy_(AppKit.NSApplicationActivationPolicyAccessory)
orb = OrbOverlay()
t0 = time.monotonic()
script = [("listening", "Listening", "Go ahead, I'm listening…"), ("thinking", "Thinking", "“Hello Kael, how's the weather looking?”"),
          ("speaking", "Speaking", "It's a clear evening, 24 degrees. A light jacket should do.")]

class Tick(AppKit.NSObject):
    def tick_(self, _):
        t = time.monotonic() - t0
        if t > secs:
            app.terminate_(None)
        i = [s[0] for s in script].index(fixed) if fixed else int(t // 5) % 3
        state, title, text = script[i]
        level = abs(math.sin(t * 7.3)) * (0.5 + 0.5 * abs(math.sin(t * 1.7))) if state != "thinking" else 0
        orb.update(state, title, text, level)

ticker = Tick.alloc().init()
NSTimer.scheduledTimerWithTimeInterval_target_selector_userInfo_repeats_(1 / 12, ticker, "tick:", None, True)
app.run()
