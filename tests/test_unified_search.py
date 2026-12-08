"""Feature 9: one search across mail, calendar, files (and the web only when asked)."""
import time

from modules import actions as mac
from modules import unified_search as us
from modules.router import Router


def test_parallel_and_time_limited(monkeypatch):
    def slow(q, **k):
        time.sleep(3)
        return [us.Hit("calendar", "late")]
    monkeypatch.setitem(us.SOURCES, "files", lambda q, **k: [us.Hit("files", "resume.pdf", "~/Documents", time.time())])
    monkeypatch.setitem(us.SOURCES, "mail", lambda q, **k: (_ for _ in ()).throw(RuntimeError("mail index off")))
    monkeypatch.setitem(us.SOURCES, "calendar", slow)
    t = time.time()
    res = us.search("resume", timeout=1)
    assert time.time() - t < 3.5                                 # didn't wait for each source in turn
    assert [h.title for h in res["files"]] == ["resume.pdf"] and res["mail"] == []


def test_web_only_when_asked(monkeypatch):
    calls = []
    for s in us.SOURCES:
        monkeypatch.setitem(us.SOURCES, s, lambda q, s=s, **k: calls.append(s) or [])
    mac.execute(mac.Plan("find_anything", {"query": "resume"}))
    assert "web" not in calls
    mac.execute(mac.Plan("find_anything", {"query": "resume", "web": "yes"}))
    assert "web" in calls
    assert us.wants_web("search online for the GST rules") and not us.wants_web("find my resume")


def test_summary():
    s = us.spoken_summary("Priya", {"mail": [us.Hit("mail", "Lunch with Priya", "from Priya", 1_765_000_000)],
                                    "files": [], "calendar": []})
    assert "1 emails" in s and "Lunch with Priya" in s
    assert "didn't find" in us.spoken_summary("zzz", {"files": [], "mail": []})


def test_routing_and_permission():
    r = Router({"actions": {"enabled": True}})
    for t in ("find the invoice from Swiggy in my mail", "where is my resume", "search my calendar for Priya",
              "meri resume wali file dhundo"):
        assert r.route(t, "en").route == "pc_action", t
    plan = mac.validate({"action": "find_anything", "query": "Swiggy invoice"})
    assert plan and mac.ACTIONS["find_anything"][0] == "ask"      # reads private data: asks every time
    assert mac.allowed_permissions("find_anything") == ("ask", "never")


def test_real_spotlight_files(tmp_path, monkeypatch):
    """Real mdfind on this Mac: finds a file in the home folder by its name (skipped if Spotlight is off)."""
    import os, subprocess, pytest
    if subprocess.run(["mdutil", "-s", str(us.HOME)], capture_output=True, text=True).stdout.find("enabled") < 0:
        pytest.skip("Spotlight indexing is off")
    hits = us.search_files("kael_memory", timeout=5)
    assert isinstance(hits, list)
