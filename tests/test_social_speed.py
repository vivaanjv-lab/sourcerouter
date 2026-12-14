"""Blocking heavy requests + parallel sites: the two speed changes must stay honest.

Run: pytest -q tests/test_social_speed.py
"""
import sys, types
from sourcerouter.readers import social


class _Route:
    def __init__(self, kind):
        self.request = types.SimpleNamespace(resource_type=kind)
        self.aborted = False
        self.continued = False

    def abort(self):
        self.aborted = True

    def continue_(self):
        self.continued = True


def test_block_heavy_aborts_only_bytes_the_text_reader_never_uses():
    for kind in ("image", "media", "font", "stylesheet"):
        r = _Route(kind)
        social.block_heavy(r)
        assert r.aborted and not r.continued, kind
    for kind in ("document", "script", "xhr", "fetch"):
        r = _Route(kind)
        social.block_heavy(r)
        assert r.continued and not r.aborted, kind


def test_block_heavy_survives_a_dead_route():
    class Dead:
        @property
        def request(self):
            raise RuntimeError("route already handled")
        def abort(self):
            raise AssertionError("must not raise")
    social.block_heavy(Dead())


def test_env_toggles(monkeypatch):
    monkeypatch.delenv("SOURCEROUTER_BLOCK_HEAVY", raising=False)
    monkeypatch.delenv("SOURCEROUTER_SOCIAL_PARALLEL", raising=False)
    assert social.block_heavy_enabled() and social.parallel_enabled()
    monkeypatch.setenv("SOURCEROUTER_BLOCK_HEAVY", "0")
    monkeypatch.setenv("SOURCEROUTER_SOCIAL_PARALLEL", "0")
    assert not social.block_heavy_enabled() and not social.parallel_enabled()


def _fake_playwright(monkeypatch):
    fake = types.ModuleType("playwright.sync_api")

    class CM:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    fake.sync_playwright = lambda: CM()
    monkeypatch.setitem(sys.modules, "playwright", types.ModuleType("playwright"))
    monkeypatch.setitem(sys.modules, "playwright.sync_api", fake)


def test_empty_blocked_read_retries_once_without_blocking(monkeypatch):
    calls = []
    monkeypatch.setattr(social, "_scrape", lambda pw, s, q, l, u, block: (calls.append(block), [] if block else ["it"])[1])
    monkeypatch.setattr(social, "_pause", lambda: None)
    monkeypatch.setenv("SOURCEROUTER_BLOCK_HEAVY", "1")
    _fake_playwright(monkeypatch)
    items, errs = social._read_site("x", "q", 5, None)
    assert calls == [True, False] and items == ["it"] and errs == []


def test_good_blocked_read_does_not_retry(monkeypatch):
    calls = []
    monkeypatch.setattr(social, "_scrape", lambda pw, s, q, l, u, block: (calls.append(block), ["it"])[1])
    monkeypatch.setattr(social, "_pause", lambda: None)
    monkeypatch.setenv("SOURCEROUTER_BLOCK_HEAVY", "1")
    _fake_playwright(monkeypatch)
    items, errs = social._read_site("x", "q", 5, None)
    assert calls == [True] and items == ["it"] and errs == []


def test_login_wall_still_stops_and_never_retries(monkeypatch):
    calls = []

    def scrape(pw, s, q, l, u, block):
        calls.append(block)
        raise social.Refused("login wall or challenge detected; stopped without retrying")

    monkeypatch.setattr(social, "_scrape", scrape)
    monkeypatch.setattr(social, "_pause", lambda: None)
    monkeypatch.setenv("SOURCEROUTER_BLOCK_HEAVY", "1")
    _fake_playwright(monkeypatch)
    items, errs = social._read_site("x", "q", 5, None)
    assert calls == [True] and items == [] and "login wall" in errs[0]


def test_parallel_read_merges_sites(monkeypatch):
    monkeypatch.setenv("SOURCEROUTER_SOCIAL", "1")
    monkeypatch.delenv("SOURCEROUTER_SOCIAL_PARALLEL", raising=False)
    monkeypatch.delenv("SOURCEROUTER_IG_USERNAME", raising=False)
    # read() gates on playwright being importable, which is the optional [social] extra. This test
    # is about the merge, not about that gate, so stand playwright in like the tests above do:
    # otherwise the suite fails on a plain `pip install -e ".[dev]"` where the extra is absent.
    _fake_playwright(monkeypatch)
    monkeypatch.setattr(social, "state_path", lambda site: __file__)
    seen = []

    def read_site(site, query, limit, ig_user):
        seen.append(site)
        return [f"{site}-item"], []

    monkeypatch.setattr(social, "_read_site", read_site)
    res = social.read("parse pdf tables", limit=5)
    assert sorted(seen) == ["linkedin", "x"]
    assert sorted(res.items) == ["linkedin-item", "x-item"]


# ---- Instagram's own saved-posts JSON: the fast path, with the render kept as fallback ----
IG_PAYLOAD = {"items": [
    {"media": {"code": "ABC123", "caption": {"text": "parse pdf tables with camelot in python"}}},
    {"media": {"code": "DEF456", "caption": {"text": "unrelated reel about coffee"}}},
    {"media": {"code": "", "caption": {"text": "no code, skipped"}}},
], "more_available": True}


def test_parse_ig_json_reads_caption_and_builds_permalink():
    posts = social.parse_ig_json(IG_PAYLOAD)
    assert [p["url"] for p in posts] == ["https://www.instagram.com/p/ABC123/", "https://www.instagram.com/p/DEF456/"]
    assert posts[0]["text"].startswith("parse pdf tables")
    assert social.filter_saved(posts, "parse pdf tables")[0]["url"].endswith("/ABC123/")
    assert social.parse_ig_json({}) == []


def test_ig_json_uses_csrf_from_the_saved_session(monkeypatch, tmp_path):
    state = tmp_path / "ig.json"
    state.write_text('{"cookies":[{"name":"csrftoken","value":"tok123"},{"name":"sessionid","value":"s"}]}')
    monkeypatch.setattr(social, "state_path", lambda site: str(state))
    seen = {}

    class Resp:
        status = 200
        def json(self):
            return IG_PAYLOAD

    class Req:
        def get(self, url, headers=None, timeout=None):
            seen["url"], seen["headers"] = url, headers
            return Resp()

    ctx = types.SimpleNamespace(request=Req())
    posts = social._ig_saved_json(ctx)
    assert len(posts) == 2
    assert "feed/saved/posts" in seen["url"]
    assert seen["headers"]["x-csrftoken"] == "tok123"


def test_ig_api_login_wall_is_refused_not_retried(monkeypatch, tmp_path):
    state = tmp_path / "ig.json"
    state.write_text('{"cookies":[]}')
    monkeypatch.setattr(social, "state_path", lambda site: str(state))

    class Resp:
        status = 401
        def json(self):
            return {}

    ctx = types.SimpleNamespace(request=types.SimpleNamespace(get=lambda *a, **k: Resp()))
    try:
        social._ig_saved_json(ctx)
    except social.Refused as e:
        assert "login wall" in str(e)
    else:
        raise AssertionError("expected Refused")


def test_ig_falls_back_to_the_page_when_the_api_returns_nothing(monkeypatch, tmp_path):
    state = tmp_path / "ig.json"
    state.write_text('{"cookies":[]}')
    monkeypatch.setattr(social, "state_path", lambda site: str(state))
    monkeypatch.setattr(social, "budget_left", lambda site, cap=None: 5)
    monkeypatch.setattr(social, "spend", lambda site: None)
    monkeypatch.setattr(social, "_ig_saved_json", lambda ctx, count=24: [])
    rendered = []
    monkeypatch.setattr(social, "_load", lambda page, site, url: rendered.append(url))

    class Page:
        def locator(self, sel):
            return types.SimpleNamespace(count=lambda: 1)

        def eval_on_selector_all(self, sel, js):
            return [{"url": "https://www.instagram.com/p/ZZZ/", "text": "pdf tables", "caption": ""}]

    class Ctx:
        request = types.SimpleNamespace(get=lambda *a, **k: None)
        def new_page(self):
            return Page()

    class Br:
        def close(self):
            pass

    monkeypatch.setattr(social, "_open_site", lambda pw, site, block: (Br(), Ctx()))
    items = social._scrape(None, "instagram", "pdf tables", 5, "someone", False)
    assert rendered and "saved" in rendered[0]
    assert items and items[0].url.endswith("/ZZZ/")
