"""Reddit without an account: the public archives are the route that needs nothing from the user.

Reddit's own JSON refuses datacenter IPs, and the web-search fallback only returns titles. PullPush
and Arctic Shift return real posts with subreddit, score and comments, and neither needs a key. These
tests hold the parsing and the ordering without touching the network, because the network from this
machine refuses both (measured 2026-12-15: PullPush 403 Cloudflare, Arctic Shift 422 timeout).
"""
import time

from sourcerouter.models import Item
from sourcerouter.readers import reddit

PAYLOAD = {"data": [
    {"title": "pdfplumber vs camelot for tables", "permalink": "/r/python/comments/abc/x/",
     "subreddit": "python", "selftext": "which is better", "author": "someone",
     "created_utc": time.time() - 86400, "score": 42, "num_comments": 7},
    {"title": "", "permalink": "/r/python/comments/def/y/"},            # no title: dropped
    {"title": "stickied mod post", "permalink": "/r/python/comments/ghi/z/", "stickied": True},
    {"title": "no permalink but an id", "id": "jkl", "subreddit": "learnpython", "score": 3},
]}


def test_archive_payload_is_parsed_into_real_posts():
    items = reddit.parse_archive_json(PAYLOAD, 10)
    assert [i.title for i in items] == ["pdfplumber vs camelot for tables", "no permalink but an id"]
    first = items[0]
    assert first.url == "https://www.reddit.com/r/python/comments/abc/x/"
    assert first.extra["subreddit"] == "python" and first.score == 42 and first.comments == 7
    assert items[1].url == "https://www.reddit.com/r/learnpython/comments/jkl/"


def test_pullpush_is_tried_first_and_its_posts_are_kept(monkeypatch):
    calls = []

    def fake(host, params, timeout=8.0):
        calls.append(host)
        return (PAYLOAD, "") if host == "pullpush" else (None, "arctic answered 422")

    monkeypatch.setattr(reddit, "_archive_json", fake)
    res = reddit._via_archive("pdfplumber camelot", 5)
    assert res.items and calls == ["pullpush"]
    assert "PullPush" in res.note


def test_arctic_shift_is_the_second_route(monkeypatch):
    calls = []

    def fake(host, params, timeout=8.0):
        calls.append(host)
        return (None, "pullpush answered 403") if host == "pullpush" else (PAYLOAD, "")

    monkeypatch.setattr(reddit, "_archive_json", fake)
    # Arctic Shift is only asked when the question names a subreddit: its docs say a keyword search over
    # everything times out, so the reader does not send one.
    res = reddit._via_archive("r/python pdfplumber camelot", 5)
    assert res.items and calls == ["pullpush", "arctic"]
    assert "Arctic Shift" in res.note and "pullpush answered 403" in res.note


def test_both_archives_blocked_says_so_instead_of_returning_nothing(monkeypatch):
    monkeypatch.setattr(reddit, "_archive_json", lambda *a, **k: (None, "pullpush answered 403"))
    res = reddit._via_archive("pdfplumber", 5)
    assert not res.items and "403" in res.error


def test_a_failing_archive_call_is_caught_not_raised(monkeypatch):
    class Boom:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def get(self, url, params=None):
            raise TimeoutError("too slow")

    monkeypatch.setattr(reddit, "client", lambda *a, **k: Boom())
    payload, why = reddit._archive_json("pullpush", {"q": "x"})
    assert payload is None and "TimeoutError" in why
    res = reddit._via_archive("anything", 3)
    assert not res.items and "TimeoutError" in res.error


def test_the_reader_falls_through_to_the_archive_before_web_search(monkeypatch):
    from sourcerouter.models import ReaderResult
    monkeypatch.delenv("REDDIT_CLIENT_ID", raising=False)
    monkeypatch.delenv("REDDIT_CLIENT_SECRET", raising=False)
    monkeypatch.setattr(reddit, "creds", lambda: {})
    monkeypatch.setattr(reddit, "_via_json", lambda q, n: ReaderResult("reddit", [], error="403 from reddit"))
    monkeypatch.setattr(reddit, "_via_archive", lambda q, n: ReaderResult("reddit", reddit.parse_archive_json(PAYLOAD, n), note="PullPush archive"))
    monkeypatch.setattr(reddit, "_via_web", lambda q, n: (_ for _ in ()).throw(AssertionError("web search should not run")))
    res = reddit._read("pdfplumber camelot")
    assert res.items and "PullPush" in res.note and "403 from reddit" in res.note
