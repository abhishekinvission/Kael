"""Render the Settings page offscreen with this Mac's real state and save PNGs (no Screen Recording
permission needed). For checking the design.
usage: .venv/bin/python scripts/snap_settings.py <out_prefix> <light|dark> page1,page2,..."""
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import AppKit
import WebKit
from Foundation import NSURL, NSMakeRect, NSDate, NSRunLoop

from modules import paths
from modules.settings_window import Api

prefix, mode, pages = sys.argv[1], sys.argv[2], sys.argv[3].split(",")
state = Api().get_state()
if os.environ.get("IM_STATE"):           # show a permission state other than this process's own
    state["permissions"]["input_monitoring"] = os.environ["IM_STATE"]
from modules.settings_window import settings_html
html = open(os.environ["HTML"], encoding="utf-8").read() if os.environ.get("HTML") else settings_html()
from modules.memory import Memory
facts = Memory(os.environ.get("MEMDB") or None).all_facts()   # MEMDB = show a test memory instead of yours
stub = """<script>
const STATE = %s; const FACTS = %s; const ok = async () => ({ok: true});
window.pywebview = { api: { get_state: async () => JSON.parse(JSON.stringify(STATE)), set_setting: ok, open_privacy: ok,
  request_microphone: ok, request_input_monitoring: ok, start_ollama: ok, save_key: ok, remove_key: ok,
  mic_start: async () => true, mic_level: async () => 0.3, mic_stop: ok, play_sample: ok,
  memory_facts: async () => FACTS, memory_delete: ok, memory_forget_all: ok,
  approvals: async () => [{text: 'Create a note in Notes', when: '04 Dec 2026'}, {text: 'Lock the screen', when: '04 Dec 2026'}], forget_approvals: ok } };
setTimeout(() => window.dispatchEvent(new Event('pywebviewready')), 50);
</script>""" % (json.dumps(state), json.dumps(facts))
# What sits behind a transparent sidebar: the window's vibrancy. "bug" reproduces the reported case
# (light vibrancy behind a dark-mode page). The fixed page paints its own sidebar, so this has no effect.
behind = os.environ.get("BEHIND", "#2b2b2e" if mode == "dark" else "#e3e5ea")
page = html.replace("<body>", f"<body><style>html{{background:{behind}}}</style>" + stub, 1)
tmp = os.path.join(tempfile.mkdtemp(), "settings.html")
open(tmp, "w", encoding="utf-8").write(page)

app = AppKit.NSApplication.sharedApplication()
app.setAppearance_(AppKit.NSAppearance.appearanceNamed_(
    AppKit.NSAppearanceNameDarkAqua if mode == "dark" else AppKit.NSAppearanceNameAqua))
W, H = 820, 600
win = AppKit.NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(
    NSMakeRect(-3000, -3000, W, H), AppKit.NSWindowStyleMaskBorderless, AppKit.NSBackingStoreBuffered, False)
wv = WebKit.WKWebView.alloc().initWithFrame_configuration_(NSMakeRect(0, 0, W, H), WebKit.WKWebViewConfiguration.alloc().init())
win.setContentView_(wv)
win.orderBack_(None)
url = NSURL.fileURLWithPath_(tmp)
wv.loadFileURL_allowingReadAccessToURL_(url, url.URLByDeletingLastPathComponent())


def spin(sec):
    NSRunLoop.currentRunLoop().runUntilDate_(NSDate.dateWithTimeIntervalSinceNow_(sec))


spin(2.0)
for p in pages:
    wv.evaluateJavaScript_completionHandler_(f"document.querySelector('nav button[data-p=\"{p}\"]').click()", None)
    spin(0.6)
    done = {}

    def handler(img, err, p=p):
        rep = AppKit.NSBitmapImageRep.imageRepWithData_(img.TIFFRepresentation())
        rep.representationUsingType_properties_(AppKit.NSBitmapImageFileTypePNG, {}).writeToFile_atomically_(
            f"{prefix}-{p}-{mode}.png", True)
        done["ok"] = True

    wv.takeSnapshotWithConfiguration_completionHandler_(None, handler)
    for _ in range(40):
        if done:
            break
        spin(0.1)
    print("saved" if done else "FAILED", f"{prefix}-{p}-{mode}.png")
