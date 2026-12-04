"""Permission tiers: a yes is remembered only for low-risk actions."""
from modules import actions as mac
from modules.actions import Gatekeeper, Plan


def gate(tmp_path, perms=None):
    g = Gatekeeper({"actions": {"enabled": True, "permissions": perms or {}}})
    g._file = tmp_path / "approvals.json"
    return g


def test_ask_once_remembers_low_risk(tmp_path):
    g = gate(tmp_path)
    note = Plan("create_note", {"text": "buy chai"})
    assert g.permission(note) == "ask_once"
    g.remember(note)
    assert g.permission(Plan("create_note", {"text": "call mom"})) == "allow"
    g.forget_approvals()
    assert g.permission(note) == "ask_once"


def test_opening_apps_is_remembered_per_app(tmp_path):
    g = gate(tmp_path, {"open_app": "ask_once"})
    g.remember(Plan("open_app", {"app": "Figma"}))
    assert g.permission(Plan("open_app", {"app": "figma"})) == "allow"
    assert g.permission(Plan("open_app", {"app": "Terminal"})) == "ask_once"


def test_high_risk_always_asks(tmp_path):
    g = gate(tmp_path, {"ask_claude": "allow", "read_clipboard": "ask_once"})   # not allowed: falls back
    for a in ("ask_claude", "read_clipboard", "research", "claude_app"):
        p = Plan(a, {"text": "x"})
        g.remember(p)
        assert g.permission(p) == "ask"
    assert mac.allowed_permissions("research") == ("ask", "never")
