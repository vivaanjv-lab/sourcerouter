"""One term selection for every reader.

Every source here ANDs the terms it is given, so a natural-language question sent as it was asked
matches nothing. Measured 2026-12-15 on the three proof questions: HN and Stack Overflow returned
zero items for all three, with no error and no reason, and the user saw "no evidence".
"""
from sourcerouter import query as q
from sourcerouter.readers import hn, stackoverflow

LONG = ("Why does Playwright fail to launch Chromium inside Docker with a sandbox error (e.g. \"Running as "
        "root without --no-sandbox is not supported\" / chrome sandbox / setuid sandbox errors), and what do "
        "people actually do to fix it? Include official Playwright Docker guidance, common flags like "
        "--no-sandbox, seccomp/AppArmor issues, and real-world fixes from GitHub issues, Stack Overflow, and docs.")

RUN04 = ("fix No usable sandbox error running Playwright Chromium Docker as root Playwright browser fails "
         "Docker container running as root error Chromium sandbox --no-sandbox seccomp workarounds")


def test_padding_generic_words_and_years_are_dropped():
    built = q.build(LONG)
    for padding in ("Include", "official", "guidance", "people", "actually", "real-world", "docs", "running"):
        assert padding not in built, padding
    assert "2026" not in q.build("uv faster pip python packages 2026 benchmark 2025-2026")


def test_the_subject_survives_a_long_question():
    built = q.build(LONG)
    assert "Playwright" in built and "Docker" in built and "sandbox" in built


def test_a_flag_survives_the_cut():
    assert "--no-sandbox" in q.build(RUN04)


def test_queries_never_grow_past_what_an_anding_index_can_match():
    assert len(q.terms(" ".join("w%d" % i for i in range(60)))) <= q.MAX_TERMS
    assert len(q.build(LONG).split()) <= q.MAX_TERMS


def test_a_query_of_pure_noise_is_still_asked():
    assert q.build("Include official guidance docs") == "Include official guidance docs"


def test_relaxations_end_with_the_subject_not_the_error_quote():
    steps = q.relaxations("fix No usable sandbox error running Playwright Chromium Docker as root")
    assert steps[0] == q.build("fix No usable sandbox error running Playwright Chromium Docker as root")
    assert steps[-1] in ("Playwright Chromium", "Playwright Chromium Docker")
    assert all(len(s.split()) <= q.MAX_PLAIN for s in steps)


class _Resp:
    status_code = 200

    def __init__(self, payload):
        self._payload = payload

    def raise_for_status(self):
        pass

    def json(self):
        return self._payload


class _Client:
    """A stand-in for the HTTP client: answers only the query strings in `answers`."""

    def __init__(self, answers):
        self.answers, self.asked = answers, []

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def get(self, url, params=None, **kw):
        params = params or {}
        if str(params.get("tags", "")).startswith("comment"):
            return _Resp({"hits": []})
        asked = params.get("query", "")
        self.asked.append(asked)
        return _Resp({"hits": self.answers.get(asked, [])})


def test_a_long_question_still_finds_the_hit_the_index_has(monkeypatch):
    """The index only answers the short form; the reader has to get there on its own."""
    hit = [{"objectID": "1", "title": "Playwright sandbox in Docker", "author": "someone", "created_at_i": 1}]
    client = _Client({"Playwright Chromium": hit})
    monkeypatch.setattr(hn, "client", lambda *a, **k: client)
    res = hn.read(LONG, 5)
    assert res.items, res.skipped
    assert len(client.asked) > 1                  # it narrowed the query instead of giving up
    assert client.asked[-1] == "Playwright Chromium"


def test_a_reader_that_finds_nothing_says_why(monkeypatch):
    monkeypatch.setattr(hn, "client", lambda *a, **k: _Client({}))
    res = hn.read(LONG, 5)
    assert res.items == [] and res.error == ""
    assert "no Hacker News stories matched" in res.skipped
    assert "asked" in res.skipped                 # what it actually searched for


def test_stack_overflow_carries_the_same_reason(monkeypatch):
    monkeypatch.setattr(stackoverflow, "_search", lambda c, qq, limit: [])
    monkeypatch.setattr(stackoverflow, "client", lambda *a, **k: _Client({}))
    res = stackoverflow.read(LONG, 5)
    assert res.items == [] and "no Stack Overflow questions matched" in res.skipped


def test_a_reader_error_names_the_reader_and_the_query(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("network down")

    monkeypatch.setattr(hn, "client", boom)
    res = hn.read(LONG, 5)
    assert "couldn't read Hacker News" in res.error and "Playwright" in res.error
