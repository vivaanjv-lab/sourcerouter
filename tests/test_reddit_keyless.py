"""Reddit in December 2026: the keyless routes that are left, and the ones that are gone.

Reddit closed unauthenticated .json in mid-2026, put Old Reddit behind a login in July, and retired RSS
feeds on 2026-11-13. So the honest reader does three things this file holds: it asks Arctic Shift the way
its docs say to ask (a subreddit or an author, never a keyword search over everything), it says what a
route cannot give instead of letting a thin answer look like a full one, and it can be pointed at one
question to report every route on its own, because the sandbox's IP is blocked and the user's is not.

No test here touches the network: the routes are monkeypatched, and the payloads are the shapes the
archives document.
"""
import time

from sourcerouter import evidence
from sourcerouter.models import Item, ReaderResult
from sourcerouter.readers import reddit

PAYLOAD = {"data": [
    {"title": "permission denied on docker.sock", "permalink": "/r/docker/comments/aaa/x/",
     "subreddit": "docker", "selftext": "usermod -aG docker", "author": "someone",
     "created_utc": time.time() - 86400, "score": 12, "num_comments": 4},
]}


# ---------------------------------------------------------------- the subreddit Arctic Shift needs

def test_a_question_that_names_a_subreddit_is_read_and_one_that_does_not_is_not_sent(monkeypatch):
    sent = []

    def fake(host, params, timeout=8.0):
        sent.append(params)
        return PAYLOAD, ""

    monkeypatch.setattr(reddit, "_archive_json", fake)
    assert reddit.subreddit_in("r/docker permission denied") == "docker"
    assert reddit.subreddit_in("permission denied in docker") == ""

    res = reddit._via_arctic("permission denied in docker", 5)
    assert not res.items and not sent
    assert "needs a subreddit" in res.skipped

    res = reddit._via_arctic("r/docker permission denied", 5)
    assert res.items and sent and sent[0]["subreddit"] == "docker"
    # the subreddit is the narrowing, so it is not left in the keyword search as well
    assert "r/docker" not in sent[0]["query"]
    assert "Arctic Shift" in res.note and "r/docker" in res.note


def test_a_429_is_paused_once_and_then_the_search_is_narrowed_to_a_window(monkeypatch):
    calls = []
    slept = []

    def fake(host, params, timeout=8.0):
        calls.append(dict(params))
        if len(calls) == 1:
            return None, "arctic answered 429"
        if len(calls) == 2:
            return None, "arctic answered 422"
        return PAYLOAD, ""

    monkeypatch.setattr(reddit, "_archive_json", fake)
    monkeypatch.setattr(reddit.time, "sleep", lambda s: slept.append(s))

    res = reddit._via_arctic("r/docker permission denied", 5)
    assert res.items
    assert slept == [reddit.ARCTIC_BACKOFF_S]          # one pause, on the 429 only
    assert len(calls) == 3
    assert "after" not in calls[1]                      # the 429 retry is the same search
    assert calls[2]["after"] and calls[2]["limit"] <= 25  # the third is the narrow window
    assert "90 days" in res.note


def test_arctic_refusing_both_ways_says_which_two_things_it_refused(monkeypatch):
    monkeypatch.setattr(reddit, "_archive_json", lambda *a, **k: (None, "arctic answered 422"))
    monkeypatch.setattr(reddit.time, "sleep", lambda s: None)
    res = reddit._via_arctic("r/docker permission denied", 5)
    assert not res.items
    assert "r/docker" in res.error and "90 days" in res.error


# ---------------------------------------------------------------- what a route cannot give

def test_an_archive_route_says_it_has_no_comment_threads(monkeypatch):
    monkeypatch.setattr(reddit, "_archive_json", lambda *a, **k: (PAYLOAD, ""))
    res = reddit._via_arctic("r/docker permission denied", 5)
    assert "comment bodies" in res.gaps


def test_the_web_route_says_it_has_no_votes_or_comments(monkeypatch):
    from sourcerouter.readers import web as web_reader

    def fake_web(q, n):
        return ReaderResult("web", [Item("web", "permission denied docker.sock",
                                         "https://www.reddit.com/r/docker/comments/aaa/x/", text="snippet")])

    monkeypatch.setattr(web_reader, "read", fake_web)
    res = reddit._via_web("docker permission denied", 5)
    assert res.items
    assert "vote counts" in res.gaps and "comment bodies" in res.gaps


def test_a_gap_is_said_in_its_own_clause_not_as_an_unread_source():
    """A source that was not read and a route that cannot see part of the question are different facts.
    Listing both under "not checked" made a gap look like a broken source, so the gap has its own
    sentence and `unread` stays a list of sources."""
    items = [Item("reddit", "permission denied on docker.sock",
                  "https://www.reddit.com/r/docker/comments/aaa/x/",
                  text="add your user to the docker group", score=12, comments=4)]
    v = evidence.verdict(items, gaps={"reddit": "Reddit comment bodies: the archive returns posts only"})
    assert "The route that served could not give: Reddit comment bodies" in v["reason"]
    assert "Not checked:" not in v["reason"]
    assert v["unread"] == []


def test_a_gap_does_not_change_an_answer_that_has_no_gaps():
    items = [Item("stackoverflow", "docker permission denied", "https://stackoverflow.com/q/1",
                  text="add the user to the docker group", score=9)]
    assert evidence.verdict(items)["unread"] == []


# ---------------------------------------------------------------- the one command the user runs

def test_probe_runs_every_route_and_names_the_one_that_answered(monkeypatch):
    monkeypatch.delenv("REDDIT_CLIENT_ID", raising=False)
    monkeypatch.delenv("REDDIT_CLIENT_SECRET", raising=False)
    monkeypatch.setattr(reddit, "creds", lambda: {})
    monkeypatch.setattr(reddit, "_via_json", lambda q, n: ReaderResult("reddit", [], error="403 from reddit"))
    monkeypatch.setattr(reddit, "_via_pullpush", lambda q, n: ReaderResult("reddit", [], error="pullpush answered 403"))
    monkeypatch.setattr(reddit, "_via_arctic", lambda q, n: ReaderResult("reddit", [], skipped="needs a subreddit"))
    monkeypatch.setattr(reddit, "_via_web", lambda q, n: ReaderResult(
        "reddit", [Item("reddit", "docker permission denied", "https://www.reddit.com/r/docker/comments/aaa/x/")],
        note="web search restricted to reddit.com",
        gaps="Reddit vote counts and comment bodies: web search returns titles and snippets only"))

    p = reddit.probe("docker permission denied")
    routes = {r["route"]: r for r in p["routes"]}
    assert list(routes) == ["oauth", "json", "pullpush", "arctic", "web"]
    assert routes["oauth"]["skipped"].startswith("no Reddit app credentials")
    assert routes["json"]["error"] == "403 from reddit"
    assert routes["arctic"]["skipped"] == "needs a subreddit"
    assert p["served"] == "web"
    assert "vote counts" in p["gaps"]

    text = reddit.probe_text(p)
    assert "answered by: web" in text and "cannot give:" in text
    assert "403 from reddit" in text and "needs a subreddit" in text


def test_probe_with_nothing_answering_says_so_rather_than_returning_an_empty_list(monkeypatch):
    monkeypatch.setattr(reddit, "creds", lambda: {})
    for name in ("_via_json", "_via_pullpush", "_via_web"):
        monkeypatch.setattr(reddit, name, lambda q, n: ReaderResult("reddit", [], error="403"))
    monkeypatch.setattr(reddit, "_via_arctic", lambda q, n: ReaderResult("reddit", [], skipped="needs a subreddit"))
    p = reddit.probe("docker permission denied")
    assert p["served"] == "" and p["gaps"] == ""
    text = reddit.probe_text(p)
    assert "no route answered" in text
    assert "home connection may not be refused" in text


def test_probe_catches_a_route_that_raises_instead_of_losing_the_whole_report(monkeypatch):
    monkeypatch.setattr(reddit, "creds", lambda: {})

    def boom(q, n):
        raise TimeoutError("too slow")

    monkeypatch.setattr(reddit, "_via_json", boom)
    monkeypatch.setattr(reddit, "_via_pullpush", lambda q, n: ReaderResult("reddit", [], error="403"))
    monkeypatch.setattr(reddit, "_via_arctic", lambda q, n: ReaderResult("reddit", [], skipped="needs a subreddit"))
    monkeypatch.setattr(reddit, "_via_web", lambda q, n: ReaderResult("reddit", [], error="403"))
    p = reddit.probe("docker permission denied")
    row = {r["route"]: r for r in p["routes"]}["json"]
    assert row["ok"] is False and "TimeoutError" in row["error"]
    assert len(p["routes"]) == 5
