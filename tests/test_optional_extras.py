"""The two optional additions: Scrapling as the hard-page fetcher, Monid as a hosted social
fallback. Every test here proves the addition stays off and harmless when it is not enabled."""
import json, sys, types
import pytest

from sourcerouter import fetch
from sourcerouter.models import Item, ReaderResult
from sourcerouter.readers import monid, reddit, youtube, READERS


# ---------- Scrapling: hard-page fetcher behind read_source ----------

def test_scrapling_off_by_default(monkeypatch):
    monkeypatch.delenv("SOURCEROUTER_SCRAPLING", raising=False)
    out = fetch.hard_page("https://example.com")
    assert "off" in out["error"] and "SOURCEROUTER_SCRAPLING" in out["error"]
    assert fetch.scrapling_enabled() is False


def test_scrapling_reports_missing_package(monkeypatch):
    monkeypatch.setenv("SOURCEROUTER_SCRAPLING", "1")
    monkeypatch.setattr(fetch, "scrapling_available", lambda: False)
    out = fetch.hard_page("https://example.com")
    assert "not installed" in out["error"]


def _fake_scrapling(body=b"<html><body><p>hard page</p></body></html>", status=200):
    """Models the real Fetcher.get signature: hard_page needs follow_redirects to exist so it can
    turn redirect following off and check each hop itself."""
    mod = types.ModuleType("scrapling.fetchers")
    seen = {}

    class Fetcher:
        @staticmethod
        def get(url, timeout=30, follow_redirects=True):
            seen["url"], seen["follow_redirects"] = url, follow_redirects
            return types.SimpleNamespace(status=status, body=body, url=url)

    mod.Fetcher = Fetcher
    mod.seen = seen
    pkg = types.ModuleType("scrapling")
    pkg.fetchers = mod
    return pkg, mod


def test_scrapling_fetches_when_enabled(monkeypatch):
    monkeypatch.setenv("SOURCEROUTER_SCRAPLING", "1")
    monkeypatch.setattr(fetch, "scrapling_available", lambda: True)
    pkg, mod = _fake_scrapling()
    monkeypatch.setitem(sys.modules, "scrapling", pkg)
    monkeypatch.setitem(sys.modules, "scrapling.fetchers", mod)
    out = fetch.hard_page("https://example.com")
    assert out["status"] == 200 and "hard page" in out["html"]
    assert mod.seen["follow_redirects"] is False, "hard_page must walk the redirect chain itself"


def test_hard_page_rejects_a_blocked_body(monkeypatch):
    monkeypatch.setenv("SOURCEROUTER_SCRAPLING", "1")
    monkeypatch.setattr(fetch, "scrapling_available", lambda: True)
    pkg, mod = _fake_scrapling(body=b"<html><body>Access denied</body></html>", status=403)
    monkeypatch.setitem(sys.modules, "scrapling", pkg)
    monkeypatch.setitem(sys.modules, "scrapling.fetchers", mod)
    out = fetch.hard_page("https://example.com")
    assert "html" not in out and "403" in out["error"]


def test_read_source_retries_through_scrapling_after_plain_failure(monkeypatch):
    monkeypatch.setattr(fetch, "_check", lambda u: None)
    monkeypatch.setenv("SOURCEROUTER_SCRAPLING", "1")

    class Boom:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def get(self, *a, **k): raise RuntimeError("403 blocked")

    monkeypatch.setattr(fetch, "client", lambda *a, **k: Boom())
    monkeypatch.setattr(fetch, "hard_page", lambda url, timeout=30: {"status": 200, "html": "<p>rescued</p>"})
    out = fetch.read_source("https://example.com/hard")
    assert out["ok"] and out["fetcher"] == "scrapling" and "rescued" in out["content"]


def test_read_source_does_not_call_scrapling_when_off(monkeypatch):
    monkeypatch.setattr(fetch, "_check", lambda u: None)
    monkeypatch.delenv("SOURCEROUTER_SCRAPLING", raising=False)

    class Boom:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def get(self, *a, **k): raise RuntimeError("403 blocked")

    monkeypatch.setattr(fetch, "client", lambda *a, **k: Boom())
    monkeypatch.setattr(fetch, "hard_page", lambda *a, **k: pytest.fail("scrapling must not run when off"))
    out = fetch.read_source("https://example.com/hard")
    assert out["ok"] is False and "403 blocked" in out["error"]


# ---------- Monid: hosted social fallback ----------

def test_monid_off_by_default(monkeypatch):
    monkeypatch.delenv("SOURCEROUTER_MONID", raising=False)
    monkeypatch.delenv("MONID_API_KEY", raising=False)
    assert monid.enabled() is False
    res = monid.search("pdf tables", "reddit")
    assert res.items == [] and "off" in res.skipped


def test_monid_needs_a_key(monkeypatch):
    monkeypatch.setenv("SOURCEROUTER_MONID", "1")
    monkeypatch.delenv("MONID_API_KEY", raising=False)
    assert monid.enabled() is False
    assert "MONID_API_KEY" in monid.why_disabled()


def test_monid_is_never_a_route():
    assert "monid" not in READERS


def test_monid_refuses_a_non_free_endpoint(monkeypatch):
    monkeypatch.setenv("SOURCEROUTER_MONID", "1")
    monkeypatch.setenv("MONID_API_KEY", "monid_live_test")
    payload, err = monid.run("/v1/paid/search")
    assert payload == {} and "not a free endpoint" in err


def test_monid_daily_cap_stops_calls(monkeypatch, tmp_path):
    counter = tmp_path / "calls.json"
    monkeypatch.setenv("SOURCEROUTER_MONID_COUNTER", str(counter))
    monkeypatch.setenv("SOURCEROUTER_MONID", "1")
    monkeypatch.setenv("MONID_API_KEY", "monid_live_test")
    monkeypatch.setenv("SOURCEROUTER_MONID_DAILY_CAP", "2")
    counter.write_text(json.dumps({monid._today(): 2}))
    payload, err = monid.run(monid.FREE["reddit"], {"query": "x"})
    assert "daily cap" in err


def test_monid_run_sends_a_free_request(monkeypatch, tmp_path):
    monkeypatch.setenv("SOURCEROUTER_MONID", "1")
    monkeypatch.setenv("MONID_API_KEY", "monid_live_test")
    monkeypatch.setenv("SOURCEROUTER_MONID_COUNTER", str(tmp_path / "c.json"))
    seen = {}

    class Resp:
        status_code = 200
        def json(self): return {"status": "COMPLETED", "output": {"posts": [{"title": "t", "url": "https://www.reddit.com/r/x/1", "score": 5}]}}

    class C:
        def __init__(self, headers=None, **kw):
            seen["auth"] = (headers or {}).get("Authorization")
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def post(self, url, json=None, **k):
            seen["url"], seen["body"] = url, json
            return Resp()

    monkeypatch.setattr(monid, "client", lambda *a, **k: C(**k))
    payload, err = monid.run(monid.FREE["reddit"], {"query": "pdf"})
    assert err == "" and payload["status"] == "COMPLETED"
    assert seen["url"].endswith("/v1/run") and seen["body"]["maxCost"] == 0
    assert seen["body"]["provider"] == "sft" and seen["body"]["endpoint"] == "/free/reddit/search"
    assert seen["auth"] == "Bearer monid_live_test"
    assert monid.calls_today() == 1


def test_monid_parse_items_reads_by_shape():
    payload = {"status": "COMPLETED", "output": {"data": [
        {"title": "pdfplumber works", "url": "https://www.reddit.com/r/python/1", "score": 12,
         "num_comments": 3, "selftext": "body", "author": "someone"},
        {"title": "pdfplumber works", "url": "https://www.reddit.com/r/python/1"},
        {"videoId": "abc12345678", "title": "video title", "channel": "chan", "views": 99},
        {"kind": "listing", "children": []},
    ]}}
    items = monid.parse_items(payload, "reddit", 8)
    assert len(items) == 2
    assert items[0].source == "reddit" and items[0].score == 12 and items[0].comments == 3
    assert items[1].url == "https://www.youtube.com/watch?v=abc12345678"


def test_reddit_uses_monid_only_when_enabled(monkeypatch):
    monkeypatch.delenv("REDDIT_CLIENT_ID", raising=False)
    monkeypatch.delenv("REDDIT_CLIENT_SECRET", raising=False)
    monkeypatch.setattr(reddit, "_via_json", lambda q, n: ReaderResult("reddit", [], error="403"))
    monkeypatch.setattr(reddit, "_via_web", lambda q, n: ReaderResult("reddit", [], error="nothing"))

    monkeypatch.delenv("SOURCEROUTER_MONID", raising=False)
    assert reddit.read("pdf tables").items == []

    monkeypatch.setenv("SOURCEROUTER_MONID", "1")
    monkeypatch.setenv("MONID_API_KEY", "k")
    monkeypatch.setattr(monid, "search", lambda q, s, n=8: ReaderResult(
        "reddit", [Item("reddit", "hosted", "https://www.reddit.com/r/x/1")],
        note="monid free tier fallback (hosted, 300 calls/day)"))
    res = reddit.read("pdf tables")
    assert res.items and res.items[0].title == "hosted"
    assert "monid" in res.note


def test_youtube_uses_monid_only_when_enabled(monkeypatch):
    monkeypatch.setattr(youtube, "search", lambda q, n=8: ReaderResult("youtube", [], error="no results"))
    monkeypatch.delenv("SOURCEROUTER_MONID", raising=False)
    assert youtube.read("pdf tables").items == []

    monkeypatch.setenv("SOURCEROUTER_MONID", "1")
    monkeypatch.setenv("MONID_API_KEY", "k")
    monkeypatch.setattr(monid, "search", lambda q, s, n=8: ReaderResult(
        "youtube", [Item("youtube", "hosted video", "https://www.youtube.com/watch?v=x")],
        note="monid free tier fallback (hosted, 300 calls/day)"))
    res = youtube.read("pdf tables")
    assert res.items and res.items[0].title == "hosted video"
