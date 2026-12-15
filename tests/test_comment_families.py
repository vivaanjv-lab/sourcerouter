"""Comments under one story are one piece of evidence, not five.

Measured 2025-12-15 on `ask "uv vs pip for CI"`: the HN story plus four separate "Comment on: ..." items,
all the same thread, made up five of eight results and pushed the comparison off the list.
"""
import time

from sourcerouter import engine
from sourcerouter.models import Item, ReaderResult


def _it(title, url, trust, source="hn"):
    return Item(source, title, url, text="x", trust=trust, created_ts=time.time() - 86400)


def test_comments_fold_into_their_story():
    items = [_it("Uv overtakes pip in CI", "https://news.ycombinator.com/item?id=1", 0.64),
             _it("Comment on: Uv overtakes pip in CI", "https://news.ycombinator.com/item?id=2", 0.44),
             _it("Comment on: Uv overtakes pip in CI", "https://news.ycombinator.com/item?id=3", 0.44),
             _it("Comment on: Uv overtakes pip in CI", "https://news.ycombinator.com/item?id=4", 0.44)]
    kept, folded = engine._collapse_comment_families(items)
    assert len(kept) == 1 and folded == 3
    assert kept[0].title == "Uv overtakes pip in CI"
    assert kept[0].extra["same_thread_comments"] == 3


def test_a_comment_family_with_no_story_keeps_its_best_comment():
    items = [_it("Comment on: Uv overtakes pip in CI", "https://news.ycombinator.com/item?id=2", 0.5),
             _it("Comment on: Uv overtakes pip in CI", "https://news.ycombinator.com/item?id=3", 0.4)]
    kept, folded = engine._collapse_comment_families(items)
    assert len(kept) == 1 and folded == 1 and kept[0].url.endswith("id=2")


def test_comments_on_different_stories_stay_apart():
    items = [_it("Comment on: Uv overtakes pip in CI", "u1", 0.5),
             _it("Comment on: Python packaging in 2026", "u2", 0.5),
             _it("Uv overtakes pip in CI", "u3", 0.6)]
    kept, folded = engine._collapse_comment_families(items)
    assert folded == 0 and len(kept) == 3


def test_stories_with_the_same_title_are_not_folded_here():
    # the near-duplicate pass owns identical pages; this pass only folds comments
    items = [_it("Uv overtakes pip in CI", "https://a.example/x", 0.6),
             _it("Uv overtakes pip in CI", "https://b.example/y", 0.5)]
    kept, folded = engine._collapse_comment_families(items)
    assert folded == 0 and len(kept) == 2


def test_the_response_reports_the_folded_count(monkeypatch):
    from sourcerouter import rerank
    monkeypatch.delenv("SOURCEROUTER_LLM_KEY", raising=False)
    monkeypatch.setattr(rerank, "enabled", lambda: False)
    story = Item("hn", "Uv overtakes pip in CI", "https://news.ycombinator.com/item?id=1",
                 text="uv pip ci", created_ts=time.time() - 86400)
    comments = [Item("hn", "Comment on: Uv overtakes pip in CI", f"https://news.ycombinator.com/item?id={i}",
                     text="uv pip ci", created_ts=time.time() - 86400) for i in (2, 3)]
    monkeypatch.setitem(engine.READERS, "hn", lambda q, n=6: ReaderResult("hn", [story] + comments))
    for name in ("github", "stackoverflow", "reddit", "web", "youtube", "social"):
        monkeypatch.setitem(engine.READERS, name, lambda q, n=6: ReaderResult(name, []))
    res = engine.research("uv vs pip for CI", sources=["hn"], use_memory=False, deep=False)
    assert res["comments_folded"] == 2
    assert len(res["evidence"]) == 1
