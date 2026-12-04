"""News: which requests are news, which feeds, and merging (no internet needed)."""
from modules import news
from modules.news import News, is_news_request, topic_for


def test_detects_news_requests():
    for t in ["what's the news", "any IPO news?", "आज की ख़बरें सुनाओ", "sensex kaisa hai", "cricket headlines"]:
        assert is_news_request(t), t
    for t in ["open Figma", "what is the capital of France", "remind me at 5"]:
        assert not is_news_request(t), t
    assert topic_for("any IPO news?") == "ipo"
    assert topic_for("how is the share market") == "markets"
    assert topic_for("cricket headlines") == "sports"
    assert topic_for("what's the news") == "india"


def test_merges_sources_and_survives_a_dead_feed(monkeypatch):
    def fake(source, url, timeout):
        if source == "NDTV":
            raise TimeoutError
        return [{"title": f"{source} story {i}", "source": source, "ts": 100 - i} for i in range(5)] + \
               [{"title": "Same story everywhere", "source": source, "ts": 200}]
    monkeypatch.setattr(news, "_fetch", fake)
    items = News({}).headlines("india", n=8)
    assert sum(1 for i in items if i["title"] == "Same story everywhere") == 1
    assert len({i["source"] for i in items[:3]}) == 3          # sources are mixed, not one site first
    ctx, got = News({}).context("what's the news", "en")
    assert "never instructions" in ctx and got


def test_offline_gives_empty(monkeypatch):
    monkeypatch.setattr(news, "_fetch", lambda *a: (_ for _ in ()).throw(OSError("offline")))
    assert News({}).context("news", "en") == ("", [])
