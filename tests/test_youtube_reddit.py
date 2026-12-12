"""YouTube and Reddit readers, tested against saved payloads (no network), plus one live
check each that only runs when SOURCEROUTER_LIVE=1."""
import json, os
from pathlib import Path
import pytest

from sourcerouter.readers import youtube, reddit
from sourcerouter import router, fetch

FIX = Path(__file__).parent / "fixtures"


def test_youtube_parses_saved_search_page():
    items = youtube.parse_search(json.loads((FIX / "youtube_search.json").read_text()), 8)
    assert len(items) == 3
    first = items[0]
    assert first.source == "youtube" and first.title and first.author
    assert first.url.startswith("https://www.youtube.com/watch?v=")
    assert first.extra["video_id"] in first.url
    assert "views" in first.text.lower() or "," in first.extra["views"]


def test_youtube_limit_and_ids_unique():
    payload = json.loads((FIX / "youtube_search.json").read_text())
    items = youtube.parse_search(payload, 2)
    assert len(items) == 2
    assert len({i.extra["video_id"] for i in items}) == 2


def test_youtube_vtt_to_text():
    vtt = """WEBVTT
Kind: captions
Language: en

00:00:00.120 --> 00:00:02.480
hello <c>there</c>

00:00:02.480 --> 00:00:04.000
hello <c>there</c>

00:00:04.000 --> 00:00:06.000
second &amp; line
"""
    assert youtube.vtt_to_text(vtt) == "hello there\nsecond & line"


def test_youtube_watch_link_parsing():
    assert youtube.WATCH.search("https://www.youtube.com/watch?v=yKAuUAPREMw&t=30s").group(1) == "yKAuUAPREMw"
    assert youtube.WATCH.search("https://youtu.be/6do6SwPOqSo").group(1) == "6do6SwPOqSo"


def test_youtube_registered_and_routable():
    from sourcerouter.readers import READERS
    assert "youtube" in READERS
    assert any("youtube" in [s for s, _ in plan] for plan in [router.ROUTES[t] for t in router.ROUTES])


def test_reddit_parses_search_json():
    payload = {"data": {"children": [
        {"data": {"title": "PyMuPDF handles this well", "permalink": "/r/python/comments/abc/x/",
                  "selftext": "I used it", "author": "someone", "created_utc": 1700000000,
                  "score": 42, "num_comments": 7, "subreddit": "python"}},
        {"data": {"title": "pinned thing", "permalink": "/r/python/comments/pin/", "stickied": True}},
        {"data": {"title": "no permalink, skipped"}},
    ]}}
    items = reddit.parse_search_json(payload, 8)
    assert len(items) == 1
    it = items[0]
    assert it.url == "https://www.reddit.com/r/python/comments/abc/x/"
    assert it.score == 42 and it.comments == 7 and it.extra["subreddit"] == "python"


def test_reddit_parses_thread_json():
    payload = [
        {"data": {"children": [{"data": {"title": "How do I parse PDFs?", "selftext": "body here",
                                         "author": "op", "score": 11}}]}},
        {"data": {"children": [
            {"data": {"author": "a1", "score": 9, "body": "use pdfplumber",
                      "replies": {"data": {"children": [{"data": {"author": "a2", "score": 1, "body": "or camelot"}}]}}}},
            {"data": {"kind": "more", "data": {"count": 5}}},
        ]}},
    ]
    d = reddit.parse_thread_json(payload)
    assert d["title"] == "How do I parse PDFs?" and d["text"] == "body here"
    assert [c["body"] for c in d["comments"]] == ["use pdfplumber", "or camelot"]


def test_reddit_thread_rejects_non_thread_url(monkeypatch):
    assert reddit.thread("https://www.reddit.com/r/python/") == {}


def test_reddit_falls_back_to_web_when_json_blocked(monkeypatch):
    from sourcerouter.models import ReaderResult, Item
    monkeypatch.delenv("REDDIT_CLIENT_ID", raising=False)
    monkeypatch.delenv("REDDIT_CLIENT_SECRET", raising=False)
    monkeypatch.setattr(reddit, "_via_json", lambda q, n: ReaderResult("reddit", [], error="403"))
    monkeypatch.setattr(reddit, "_via_web", lambda q, n: ReaderResult("reddit", [Item("reddit", "t", "https://reddit.com/x")]))
    res = reddit.read("pdf tables")
    assert res.items and res.items[0].source == "reddit"


def test_reddit_uses_json_before_web(monkeypatch):
    from sourcerouter.models import ReaderResult, Item
    monkeypatch.delenv("REDDIT_CLIENT_ID", raising=False)
    monkeypatch.setattr(reddit, "_via_json", lambda q, n: ReaderResult("reddit", [Item("reddit", "json", "https://reddit.com/j")]))
    monkeypatch.setattr(reddit, "_via_web", lambda q, n: (_ for _ in ()).throw(AssertionError("web should not run")))
    assert reddit.read("pdf tables").items[0].title == "json"


def test_engine_prints_how_a_source_was_read():
    from sourcerouter import engine
    md = engine.render_markdown({"question": "q", "question_type": "code", "routing": [],
                                 "fallback_sources_added": [], "evidence": [],
                                 "cross_check": {"sources_used": [], "notes": []},
                                 "could_not_read": {}, "skipped": {},
                                 "notes": {"reddit": "json refused, used web search"},
                                 "rerank": "off", "note": "n"})
    assert "How a source was read" in md and "json refused" in md


def test_fetch_dispatches_youtube(monkeypatch):
    monkeypatch.setattr(youtube, "video", lambda u: {"video_id": "yKAuUAPREMw", "title": "T", "author": "NeuralNine",
                                                    "date": "Mar 10, 2025", "views": "48,531", "description": "d"})
    monkeypatch.setattr(youtube, "transcript", lambda v: {"skipped": "no English captions published for this video"})
    monkeypatch.setattr(fetch, "_check", lambda u: None)
    out = fetch.read_source("https://www.youtube.com/watch?v=yKAuUAPREMw")
    assert out["ok"] and out["kind"] == "youtube"
    assert "NeuralNine" in out["content"] and "no English captions" in out["content"]


@pytest.mark.skipif(os.environ.get("SOURCEROUTER_LIVE") != "1", reason="live network check")
def test_live_youtube_search():
    res = youtube.search("parse pdf tables python", 5)
    assert res.items, res.error
    assert all(i.url.startswith("https://www.youtube.com/watch?v=") for i in res.items)


@pytest.mark.skipif(os.environ.get("SOURCEROUTER_LIVE") != "1", reason="live network check")
def test_live_youtube_video():
    d = youtube.video("yKAuUAPREMw")
    assert d.get("title") and d.get("author")
