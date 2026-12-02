from modules import actions as mac

def test_validate_only_known_actions():
    assert mac.validate({"action": "open_app", "app": "Figma"}).args == {"app": "Figma"}
    assert mac.validate({"action": "run_shell", "text": "rm -rf ~"}) is None
    assert mac.validate({"action": "delete_file", "folder": "Documents"}) is None
    assert mac.validate({"action": "open_app"}) is None                      # missing app
    assert mac.validate({"action": "set_volume", "level": "30"}).args["level"] == "30"
    assert mac.validate({"action": "set_volume", "level": "30; rm"}) is None
    assert mac.validate("not a dict") is None

def test_find_app():
    assert mac.find_app("claude").stem == "Claude"
    assert mac.find_app("chrome").stem == "Google Chrome"
    assert mac.find_app("notes").stem == "Notes"
    assert mac.find_app("definitely not an app xyz") is None

def test_permissions_and_blocking():
    g = mac.Gatekeeper({"actions": {"enabled": True, "permissions": {"open_app": "ask", "lock_screen": "never",
                                                                      "web_search": "bogus"},
                                    "blocked_apps": ["whatsapp"]}})
    assert g.permission(mac.Plan("open_app", {"app": "Figma"})) == "ask"
    assert g.permission(mac.Plan("open_app", {"app": "WhatsApp"})) == "never"
    assert g.permission(mac.Plan("lock_screen")) == "never"
    assert g.permission(mac.Plan("web_search", {"query": "x"})) == "allow"   # invalid value ignored
    assert g.permission(mac.Plan("ask_claude", {"text": "x"})) == "ask"     # default: ask

def test_describe_is_exact():
    assert mac.describe(mac.Plan("ask_claude", {"text": "Design a gym app"})) == "ask Claude in the background: “Design a gym app”"
    assert mac.validate({"action": "research", "text": "latest AI news"}).action == "research"
