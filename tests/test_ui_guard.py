"""Feature 8: KAEL never presses submit, pay, post, delete or sign out, even if asked."""
import pathlib
import re

import pytest

from modules import actions as mac
from modules import ui_guard as g
from modules.router import Router

ROOT = pathlib.Path(__file__).resolve().parent.parent


@pytest.mark.parametrize("label", ["Submit", "Pay now", "Buy Now", "Place order", "Post", "Publish", "Send",
                                   "Delete", "Move to Bin", "Sign out", "Log Out", "Checkout",
                                   "सबमिट", "भुगतान करें", "पोस्ट", "डिलीट", "साइन आउट", "भेजें"])
def test_blocked_labels(label):
    with pytest.raises(g.Blocked):
        g.check_click(label)


@pytest.mark.parametrize("label", ["Open", "Search", "Cancel", "Next", "Download", "Postman", "Payroll report",
                                   "Sender", "New note"])
def test_allowed_labels(label):
    g.check_click(label)


@pytest.mark.parametrize("script", [
    'tell application "System Events" to key code 36',
    'tell application "System Events" to keystroke return',
    'tell application "System Events" to tell process "Safari" to click button "Pay now" of window 1',
    'tell application "System Events" to tell process "Mail" to click menu item "Delete" of menu 1',
    'tell application "System Events" to keystroke "q" using {command down, shift down}',
])
def test_blocked_scripts(script):
    with pytest.raises(g.Blocked):
        g.check_script(script)


def test_actions_layer_blocks_before_running(monkeypatch):
    ran = []
    monkeypatch.setattr(mac, "_run", lambda cmd, timeout=10: ran.append(cmd) or "")
    with pytest.raises(g.Blocked):
        mac._osa('tell application "System Events" to click button "Submit" of window 1')
    assert ran == []                                            # osascript never started
    mac._osa('tell application "System Events" to keystroke "q" using {control down, command down}')  # lock screen ok
    assert ran


def test_claude_app_never_presses_return(monkeypatch):
    scripts = []
    monkeypatch.setattr(mac, "find_app", lambda name: pathlib.Path("/Applications/Claude.app"))
    monkeypatch.setattr(mac, "_run", lambda cmd, timeout=10: (scripts.append(cmd[-1]) if cmd[0] == "osascript" else None)
                        or ("Claude" if "frontmost" in cmd[-1] else ""))
    monkeypatch.setattr(mac.subprocess, "run", lambda *a, **k: type("R", (), {"stdout": ""})())
    monkeypatch.setattr(mac.time, "sleep", lambda s: None)
    out = mac._ask_claude("write a poem")
    typing = [s for s in scripts if "keystroke" in s]
    assert typing and not any(re.search(r"key code 36|keystroke return", s) for s in typing)
    assert "Press Return" in out


@pytest.mark.parametrize("text", ["submit the form", "click submit", "pay the electricity bill", "please pay now",
                                  "sign me out of gmail", "log out", "post this on LinkedIn", "delete this email",
                                  "press the send button", "पेमेंट कर दो", "साइन आउट करो", "submit kar do"])
def test_spoken_requests_refused(text):
    assert g.refuses_request(text)
    assert Router({"actions": {"enabled": True}}).route(text, "en").route == "pc_action"


@pytest.mark.parametrize("text", ["how do I submit a form in html?", "what is a blog post?", "open the post office website",
                                  "what's the pay scale of a designer", "remind me to pay the bill at 6"])
def test_questions_are_not_refused(text):
    assert not g.refuses_request(text)


def test_engine_says_no(monkeypatch):
    from modules.engine import Assistant
    a = Assistant({"audio": {"tap_threshold_s": 0.3}}, log=lambda m: None)
    said = []
    a.tts = type("T", (), {"speak": lambda self, t, l="en": said.append(t)})()
    a.memory = None
    a.gate = type("G", (), {"enabled": True})()
    monkeypatch.setattr(mac, "log", lambda *x, **k: None)
    monkeypatch.setattr(mac, "understand", lambda *x: pytest.fail("must refuse before planning"))
    assert a._do_action("click the pay now button", "en") is True
    assert "never press" in said[0]
