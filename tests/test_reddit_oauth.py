"""Reddit through its OAuth API with app credentials. No network: the HTTP layer is faked, so the
test proves the request shape, the parsing and the fallbacks, not that Reddit answers."""
import json
import pytest

from sourcerouter.models import ReaderResult, Item
from sourcerouter.readers import reddit

SEARCH_PAYLOAD = {"data": {"children": [
    {"data": {"title": "pdfplumber works well", "permalink": "/r/python/comments/abc/x/",
              "selftext": "used it for a year", "author": "someone", "created_utc": 1700000000,
              "score": 128, "num_comments": 34, "subreddit": "python"}},
]}}


@pytest.fixture
def creds_file(tmp_path, monkeypatch):
    f = tmp_path / "reddit.json"
    f.write_text(json.dumps({"client_id": "abc123", "client_secret": "shhh", "user_agent": "sourcerouter-test/1"}))
    monkeypatch.setenv("SOURCEROUTER_REDDIT_CREDS", str(f))
    monkeypatch.setattr(reddit, "CREDS", f)
    reddit._TOKEN.update({"value": "", "exp": 0.0})
    monkeypatch.delenv("REDDIT_CLIENT_ID", raising=False)
    monkeypatch.delenv("REDDIT_CLIENT_SECRET", raising=False)
    yield f
    reddit._TOKEN.update({"value": "", "exp": 0.0})


def test_no_credentials_means_no_oauth_attempt(monkeypatch, tmp_path):
    monkeypatch.setattr(reddit, "CREDS", tmp_path / "missing.json")
    assert reddit.creds() == {}
    monkeypatch.setattr(reddit, "_via_oauth", lambda q, n: pytest.fail("oauth must not run without credentials"))
    monkeypatch.setattr(reddit, "_via_json", lambda q, n: ReaderResult("reddit", [], error="403"))
    # The archives are faked too: this file says it touches no network, and when PullPush happened to answer
    # from this machine the test failed on real posts it had never mocked.
    monkeypatch.setattr(reddit, "_via_archive", lambda q, n: ReaderResult("reddit", [], error="no archive"))
    monkeypatch.setattr(reddit, "_via_web", lambda q, n: ReaderResult("reddit", [], error="nothing"))
    res = reddit.read("pdf tables")
    assert res.items == []


def test_credentials_are_read_from_the_file(creds_file):
    c = reddit.creds()
    assert c["client_id"] == "abc123" and c["client_secret"] == "shhh"


def test_token_uses_client_credentials_grant(creds_file, monkeypatch):
    seen = {}

    class R:
        status_code = 200
        def raise_for_status(self): pass
        def json(self): return {"access_token": "tok-1", "expires_in": 3600}

    class C:
        def __init__(self, **kw): pass
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def post(self, url, data=None, auth=None, headers=None, **k):
            seen.update(url=url, data=data, auth=auth, ua=(headers or {}).get("User-Agent"))
            return R()

    monkeypatch.setattr(reddit, "client", lambda *a, **k: C(**k))
    assert reddit._token() == "tok-1"
    assert seen["url"].endswith("/api/v1/access_token")
    assert seen["data"] == {"grant_type": "client_credentials"}
    assert seen["auth"] == ("abc123", "shhh")
    assert seen["ua"].startswith("sourcerouter-test")


def test_oauth_search_returns_votes_and_comments(creds_file, monkeypatch):
    monkeypatch.setattr(reddit, "_token", lambda: "tok-1")

    class R:
        status_code = 200
        def json(self): return SEARCH_PAYLOAD

    class C:
        def __init__(self, **kw): pass
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def get(self, url, params=None, headers=None, **k):
            assert url == "https://oauth.reddit.com/search"
            assert params["q"] == "pdfplumber" and params["limit"] == 5
            assert headers["Authorization"] == "bearer tok-1"
            return R()

    monkeypatch.setattr(reddit, "client", lambda *a, **k: C(**k))
    res = reddit._via_oauth("pdfplumber", 5)
    assert res.error == ""
    assert res.items[0].score == 128 and res.items[0].comments == 34
    assert "oauth" in res.note


def test_read_prefers_oauth_when_credentials_exist(creds_file, monkeypatch):
    monkeypatch.setattr(reddit, "_via_oauth", lambda q, n: ReaderResult(
        "reddit", [Item("reddit", "from api", "https://www.reddit.com/r/x/1", score=99, comments=7)],
        note="reddit oauth api with app credentials (read-only)"))
    monkeypatch.setattr(reddit, "_via_json", lambda q, n: pytest.fail("public JSON should not be needed"))
    res = reddit.read("pdfplumber")
    assert res.items[0].title == "from api" and "oauth" in res.note


def test_read_falls_back_to_json_when_oauth_fails(creds_file, monkeypatch):
    monkeypatch.setattr(reddit, "_via_oauth", lambda q, n: ReaderResult("reddit", [], error="oauth.reddit.com answered 403"))
    monkeypatch.setattr(reddit, "_via_json", lambda q, n: ReaderResult("reddit", [Item("reddit", "json", "https://www.reddit.com/r/y/1")]))
    res = reddit.read("pdfplumber")
    assert res.items[0].title == "json" and "oauth failed" in res.note


def test_missing_credentials_message_names_the_exact_file(monkeypatch, tmp_path):
    monkeypatch.setattr(reddit, "CREDS", tmp_path / "missing.json")
    monkeypatch.setattr(reddit, "_via_json", lambda q, n: ReaderResult("reddit", [], error="403"))
    monkeypatch.setattr(reddit, "_via_archive", lambda q, n: ReaderResult("reddit", [], error="archives refused"))
    monkeypatch.setattr(reddit, "_via_web", lambda q, n: ReaderResult("reddit", [Item("reddit", "web hit", "https://www.reddit.com/r/z/1")]))
    res = reddit.read("pdfplumber")
    assert str(tmp_path / "missing.json") in res.note and "sourcerouter reddit" in res.note
