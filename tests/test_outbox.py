"""Feature 7: nothing KAEL writes is sent without your press on Send in the Outbox."""
import pathlib
import re
import time

import pytest

from modules import actions as mac
from modules import outbox as ob

ROOT = pathlib.Path(__file__).resolve().parent.parent


@pytest.fixture
def box(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(ob, "_osa", lambda script, timeout=20: calls.append(script) or "")
    b = ob.Outbox(tmp_path / "outbox.db")
    b.calls = calls
    return b


def test_drafts_wait(box):
    d = box.add("email", "rahul@example.com", "I'll be late tomorrow.", "Running late")
    assert d.status == "waiting" and [x.id for x in box.waiting()] == [d.id]
    assert box.calls == []                                     # adding a draft touches neither Mail nor Messages


def test_send_needs_the_press(box):
    d = box.add("email", "rahul@example.com", "Hi")
    for bad in (None, True, "yes", {"draft_id": d.id}):
        with pytest.raises(PermissionError):
            box.send(d.id, bad)
    other = box.add("email", "a@example.com", "x")
    with pytest.raises(PermissionError):
        box.send(d.id, ob.SendPress(other.id))                 # a press on another draft
    old = ob.SendPress(d.id)
    old.pressed_at = time.time() - 120
    with pytest.raises(PermissionError):
        box.send(d.id, old)                                    # a stale press
    assert box.calls == [] and box.get(d.id).status == "waiting"


def test_send_with_press(box):
    d = box.add("email", "rahul@example.com", "Hi Rahul", "Hello")
    assert "sent" in box.send(d.id, ob.SendPress(d.id)).lower()
    assert box.get(d.id).status == "sent" and "send m" in box.calls[-1]
    with pytest.raises(ValueError):
        box.send(d.id, ob.SendPress(d.id))                     # never twice


def test_unknown_address_opens_in_mail(box, monkeypatch):
    monkeypatch.setattr(ob, "lookup_address", lambda name, kind="email": None)
    d = box.add("email", "Rahul", "Hi")
    box.send(d.id, ob.SendPress(d.id))
    assert box.get(d.id).status == "opened_in_mail" and "send m" not in box.calls[-1]


def test_only_the_outbox_ui_makes_a_press():
    """No code path in KAEL except the menu's Send button can create a SendPress or call Outbox.send."""
    for f in (ROOT / "modules").glob("*.py"):
        src = f.read_text()
        if f.name not in ("ui.py", "outbox.py"):
            assert "SendPress" not in src, f.name
            assert not re.search(r"outbox\.send\(|\.send\(\s*d(raft)?\.id", src), f.name
    ui = (ROOT / "modules" / "ui.py").read_text()
    assert ui.count("SendPress(") == 1 and "if choice == 1:" in ui


def test_voice_draft_is_only_a_draft():
    plan = mac.validate({"action": "draft_message", "channel": "email", "to": "Rahul", "text": "late tomorrow"})
    assert plan.action == "draft_message" and plan.args["to"] == "Rahul"
    assert mac.ACTIONS["draft_message"][0] == "allow"          # writing a draft is harmless; sending isn't possible
    with pytest.raises(mac.ActionError):
        mac.execute(plan)                                      # the action layer can't send either


def test_engine_drafts_without_sending(tmp_path, monkeypatch):
    from modules.engine import Assistant
    a = Assistant({"audio": {"tap_threshold_s": 0.3}}, log=lambda m: None)
    a.outbox = ob.Outbox(tmp_path / "o.db")
    sent = []
    monkeypatch.setattr(ob, "_osa", lambda *x, **k: sent.append(x))
    monkeypatch.setattr(ob, "write_draft", lambda llm, ch, to, text: ("Late", "Hi Rahul, I'll be late tomorrow."))
    a.tts = type("T", (), {"speak": lambda self, t, l="en": None})()
    a.llm, a.memory = None, None
    plan = mac.Plan("draft_message", {"channel": "email", "to": "Rahul", "text": "late tomorrow"})
    assert a._draft_message("email Rahul I'm late", plan, "en") is True
    assert len(a.outbox.waiting()) == 1 and sent == []
