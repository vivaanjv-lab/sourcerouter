"""X has no free unauthenticated search. The reader says that by returning thin web coverage, labelled,
or nothing with a reason - never an empty list that looks like X had no opinion."""
from sourcerouter.models import Item, ReaderResult
from sourcerouter.readers import social, web


def _stub(monkeypatch, items):
    monkeypatch.setattr(web, "read", lambda q, n=8: ReaderResult("web", list(items)))


def test_only_x_links_are_kept_and_each_says_where_it_came_from(monkeypatch):
    _stub(monkeypatch, [Item("web", "post", "https://x.com/a/status/1", text="s"),
                        Item("web", "old post", "https://twitter.com/b/status/2", text="t"),
                        Item("web", "blog", "https://example.com/x")])
    res = social.x_via_web("playwright sandbox", 5)
    assert len(res.items) == 2
    assert all("thin" in i.extra["via"] for i in res.items)
    assert "web search on x.com" in res.note and "session" in res.note


def test_nothing_found_says_x_needs_a_session(monkeypatch):
    _stub(monkeypatch, [])
    res = social.x_via_web("playwright sandbox", 5)
    assert not res.items and "session" in res.skipped


def test_a_web_search_failure_is_reported_as_itself(monkeypatch):
    monkeypatch.setattr(web, "read", lambda q, n=8: ReaderResult("web", [], error="DuckDuckGo challenged"))
    res = social.x_via_web("q", 3)
    assert not res.items and "DuckDuckGo challenged" in res.error


def test_the_query_is_restricted_to_the_site(monkeypatch):
    seen = {}

    def fake(q, n=8):
        seen["q"] = q
        return ReaderResult("web", [])
    monkeypatch.setattr(web, "read", fake)
    social.x_via_web("playwright sandbox", 3)
    assert seen["q"].startswith("site:x.com ")
