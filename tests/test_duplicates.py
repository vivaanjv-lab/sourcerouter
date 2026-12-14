"""One page is not six pieces of evidence.

Measured 2026-12-15: a Poetry-vs-pip-tools question came back as the Poetry homepage six times under
six slightly different titles, which pushed the actual comparison off the list.
"""
import time

from sourcerouter import engine
from sourcerouter.models import Item


def _it(title, url, trust=0.5):
    return Item("web", title, url, text="x", trust=trust, created_ts=time.time())


def test_the_same_page_under_different_titles_is_kept_once():
    items = [
        _it("Poetry: Dependency Management for Python", "https://python-poetry.org/"),
        _it("Poetry - Python dependency management and packaging", "https://python-poetry.org/docs/"),
        _it("Poetry: Python dependency management and packaging made easy", "https://example.com/poetry"),
        _it("pip-tools: a set of tools to keep your pinned dependencies fresh", "https://pypi.org/pip-tools"),
    ]
    kept, collapsed = engine._collapse_near_duplicates(items)
    assert collapsed == 2
    assert [k.title for k in kept] == ["Poetry: Dependency Management for Python",
                                       "pip-tools: a set of tools to keep your pinned dependencies fresh"]


def test_thread_comments_are_not_collapsed():
    items = [_it("Comment on: Is Bun ready?", "https://news.ycombinator.com/item?id=1"),
             _it("Comment on: Is Bun ready?", "https://news.ycombinator.com/item?id=2")]
    kept, collapsed = engine._collapse_near_duplicates(items)
    assert collapsed == 0 and len(kept) == 2


def test_different_pages_are_left_alone():
    items = [_it("Docker permission denied on the socket", "https://example.com/a"),
             _it("Kubernetes pod crash loop debugging", "https://example.com/b"),
             _it("Postgres index not used by the planner", "https://example.com/c")]
    kept, collapsed = engine._collapse_near_duplicates(items)
    assert collapsed == 0 and len(kept) == 3


def test_the_response_reports_how_many_it_collapsed(monkeypatch):
    from sourcerouter import rerank
    monkeypatch.delenv("SOURCEROUTER_LLM_KEY", raising=False)
    monkeypatch.setattr(rerank, "enabled", lambda: False)
    from sourcerouter.models import ReaderResult
    dup = Item("github", "Poetry: Dependency Management for Python", "https://github.com/python-poetry/poetry",
               text="poetry dependency management python", created_ts=time.time() - 86400)
    dup2 = Item("github", "Poetry: Python dependency management and packaging",
                "https://github.com/python-poetry/poetry-docs", text="poetry dependency management python",
                created_ts=time.time() - 86400)
    monkeypatch.setitem(engine.READERS, "github", lambda q, n=6: ReaderResult("github", [dup, dup2]))
    for name in ("hn", "stackoverflow", "reddit", "web", "youtube", "social"):
        monkeypatch.setitem(engine.READERS, name, lambda q, n=6: ReaderResult(name, []))
    res = engine.research("poetry dependency management python", sources=["github"], use_memory=False, deep=False)
    assert res["duplicates_collapsed"] == 1
    assert len(res["evidence"]) == 1
