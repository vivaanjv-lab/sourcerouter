import time
from sourcerouter import router, trust
from sourcerouter.models import Item


def test_routes():
    assert router.classify("is cursor worth it vs claude code") == "opinion"
    assert router.classify("how to implement a rate limiter in python") == "code"
    assert router.classify("openai announced a new model today") == "news"
    assert router.route("random words")[0] == "general"


def test_memory_boost_reorders(tmp_path, monkeypatch):
    monkeypatch.setenv("SOURCEROUTER_DB", str(tmp_path / "m.db"))
    from sourcerouter import memory
    for _ in range(3):
        memory.record("opinion", "web", 5, 0.95)
        memory.record("opinion", "reddit", 5, 0.1)
    b = memory.boosts("opinion")
    _, plan = router.route("is X worth it", b)
    assert plan[0][0] != "reddit"


def test_hype_penalised_experience_rewarded():
    now = time.time()
    hype = trust.score_item(Item("web", "Game changer! 10x your python", "u", text="link in bio, sponsored"), "python", now)
    real = trust.score_item(Item("reddit", "I used it in production for 8 months", "u", text="worked for me, v2.1.0 https://x.y", score=120, comments=40, created_ts=now - 86400), "python production", now)
    assert real.trust > hype.trust


def test_disagreement_shown():
    a = Item("reddit", "I love it, works great", "u1", trust=0.6)
    b = Item("hn", "Avoid it, buggy and slow", "u2", trust=0.5)
    cc = trust.cross_check([a, Item("hn", "Love it, recommend", "u3", trust=0.4), b, Item("web", "Terrible, waste of time", "u4", trust=0.4)])
    assert cc["disagreement"] and cc["for"] and cc["against"]


def test_social_off_by_default(monkeypatch):
    """No logged-in reading unless asked for. Without a session the reader falls back to a thin web
    search on x.com and says so; with SOURCEROUTER_X_WEB=0 it does not even do that."""
    monkeypatch.delenv("SOURCEROUTER_SOCIAL", raising=False)
    from sourcerouter.readers import social, web
    from sourcerouter.models import Item, ReaderResult
    monkeypatch.setenv("SOURCEROUTER_X_WEB", "0")
    assert "off by default" in social.read("x").skipped
    monkeypatch.setenv("SOURCEROUTER_X_WEB", "1")
    monkeypatch.setattr(web, "read", lambda q, n=8: ReaderResult("web", [
        Item("web", "a post about playwright", "https://x.com/someone/status/1", text="sandbox notes"),
        Item("web", "a blog", "https://example.com/x")]))
    res = social.read("playwright sandbox")
    assert [i.url for i in res.items] == ["https://x.com/someone/status/1"]
    assert "thin" in res.items[0].extra["via"] and "web search" in res.note


def test_sandbox_rejects_bad_url():
    from sourcerouter import sandbox
    assert not sandbox.run_repo("file:///etc", "ls")["ok"]
    assert not sandbox.run_repo("https://evil.example/a/b", "ls")["ok"]


def test_reddit_falls_back_to_web(monkeypatch):
    from sourcerouter.readers import reddit, web
    from sourcerouter.models import ReaderResult
    monkeypatch.delenv("REDDIT_CLIENT_ID", raising=False)
    fake = ReaderResult("web", [Item("web", "Q : r/learnpython", "https://www.reddit.com/r/learnpython/comments/abc/q/", text="snip"),
                                Item("web", "Blog", "https://example.com/x")])
    monkeypatch.setattr(web, "read", lambda q, n=8: fake)
    r = reddit.read("anything")
    assert [i.source for i in r.items] == ["reddit"] and r.items[0].extra["subreddit"] == "learnpython"


def test_fetch_refuses_private_and_bad_urls():
    from sourcerouter import fetch
    for u in ["http://127.0.0.1:8000/x", "http://localhost/", "file:///etc/passwd", "http://169.254.169.254/latest/meta-data/"]:
        r = fetch.read_source(u)
        assert not r["ok"] and "refused" in r["error"]


def test_comparison_and_show_hn():
    import time
    both = trust.score_item(Item("web", "Playwright vs Selenium compared", "u", text="selenium and playwright differences"), "Is Playwright better than Selenium for scraping?")
    one = trust.score_item(Item("web", "Selenium tutorial", "u", text="selenium basics"), "Is Playwright better than Selenium for scraping?")
    assert both.trust > one.trust
    show = trust.score_item(Item("hn", "Show HN: my tool", "u", text="a tool"), "is tool good")
    plain = trust.score_item(Item("hn", "Ask HN: my tool", "u", text="a tool"), "is tool good")
    assert show.trust < plain.trust
