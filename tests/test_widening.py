"""When a routed source comes back empty, widen before giving up.

Measured 2026-12-15: "FastAPI background tasks vs Celery" routed to reddit, hn and web; hn had nothing
and reddit was refused at that moment, so the answer rested on one source type - and the plan had no
source left to widen to, because for an opinion question every routed source is already in it.
"""
import time

from sourcerouter import engine, router
from sourcerouter.models import Item, ReaderResult


def _install(monkeypatch, items_for):
    calls = []

    def make(name):
        def read(query, limit=6):
            calls.append(name)
            return ReaderResult(name, list(items_for.get(name, [])))
        return read
    for name in ("hn", "github", "stackoverflow", "reddit", "web", "youtube", "social"):
        monkeypatch.setitem(engine.READERS, name, make(name))
    return calls


def test_the_fallback_can_reach_a_reader_outside_the_plan(monkeypatch):
    from sourcerouter import rerank
    monkeypatch.delenv("SOURCEROUTER_LLM_KEY", raising=False)
    monkeypatch.setattr(rerank, "enabled", lambda: False)
    calls = _install(monkeypatch, {})                 # every reader empty: widening has to happen
    res = engine.research("FastAPI background tasks vs Celery for background jobs", use_memory=False, deep=False)
    planned = [s for s, _ in router.route("FastAPI background tasks vs Celery for background jobs")[1]]
    assert set(calls) - set(planned), "a reader outside the plan must be tried when the plan comes back empty"
    assert res["fallback_sources_added"]


def test_a_working_plan_is_not_widened(monkeypatch):
    from sourcerouter import rerank
    monkeypatch.delenv("SOURCEROUTER_LLM_KEY", raising=False)
    monkeypatch.setattr(rerank, "enabled", lambda: False)
    good = Item("hn", "uv vs pip in CI benchmarks", "https://news.ycombinator.com/item?id=1",
                text="uv pip ci benchmarks", created_ts=time.time() - 86400)
    other = Item("web", "uv vs pip: a fair benchmark", "https://example.com/x",
                 text="uv pip ci benchmark", created_ts=time.time() - 86400)
    calls = _install(monkeypatch, {"hn": [good], "web": [other], "reddit": [good]})
    engine.research("uv vs pip for CI", use_memory=False, deep=False)
    assert len(calls) <= 4


def test_the_web_reader_shortens_the_query_before_giving_up(monkeypatch):
    from sourcerouter.readers import web
    seen = []

    def fake_search(qq, limit):
        seen.append(qq)
        if len(qq.split()) > 3:
            raise RuntimeError("no parsable results")
        return [Item("web", "uv vs pip benchmark", "https://example.com/a", text="uv pip benchmark")]

    monkeypatch.setattr(web, "_search", fake_search)
    monkeypatch.delenv("TAVILY_API_KEY", raising=False)
    res = web.read("uv vs pip for CI in a monorepo", 5)
    assert len(seen) == 2 and len(seen[1].split()) <= 3
    assert res.items and "shorter query" in res.note
