"""The evidence has to be citable, and "nothing answers this" has to be a different value from
"here is an answer".

Before this, both arrived as a list: eight loose matches and no matches looked the same to the
calling model, and the only way to tell was to read every snippet. These tests hold the shape a
model needs to write a sentence with a citation, and the three verdicts it needs to decide whether
to write one at all.
"""
import time

import pytest

from sourcerouter import evidence
from sourcerouter.models import Item, ReaderResult
from sourcerouter.trust import score_item

NOW = time.time()
Q = "How do I fix the No usable sandbox error when running Playwright Chromium in Docker as root?"


def _item(title, text, source="github", **kw):
    return score_item(Item(source, title, "https://example.com/x", text=text, created_ts=NOW - 86400, **kw), Q, NOW)


def test_ids_are_stable_and_ordered():
    items = [Item("github", "a", "u1"), Item("hn", "b", "u2"), Item("web", "c", "u3")]
    evidence.assign_ids(items)
    assert [i.id for i in items] == ["E1", "E2", "E3"]


def test_a_record_carries_everything_a_citation_needs():
    it = _item("Playwright Chromium sandbox in Docker as root",
               "chromium sandbox error in docker, run with --no-sandbox as root")
    evidence.assign_ids([it])
    rec = evidence.record(it)
    assert rec["id"] == "E1" and rec["cite"] == "[E1]"
    assert rec["source"] == "github" and rec["title"] and rec["url"].startswith("https://")
    assert rec["matched_terms"], "the terms the item matched are what a caller quotes as the reason"
    assert 0 <= rec["trust"] <= 1 and rec["trust_reason"], "a score without its reason is a claim"
    assert any("relevance" in r for r in rec["trust_reason"])
    assert rec["published"]  # a dated item says when it is from


def test_no_items_is_not_answerable_and_names_what_was_missing():
    v = evidence.verdict([], {"reddit": "403"}, {"hn": "no matches"})
    assert v["answerable"] is False and v["confidence"] == "none"
    assert "reddit" in v["reason"] and "hn" in v["reason"]
    assert v["unread"] == ["hn", "reddit"]


def test_results_that_do_not_cover_the_question_are_not_an_answer():
    loose = _item("Show HN: Pq, background tasks in Python", "python queue", source="hn", score=900)
    evidence.assign_ids([loose])
    v = evidence.verdict([loose])
    assert v["answerable"] is False and v["confidence"] == "low"
    assert v["citeable"] == 0 and v["best_id"] == "E1"


def test_an_answer_is_answerable_and_points_at_the_best_id():
    good = _item("Playwright Chromium sandbox error in Docker as root",
                 "no usable sandbox: run Chromium with --no-sandbox inside docker as root")
    other = score_item(Item("stackoverflow", "Playwright sandbox in Docker as root: no usable sandbox error",
                            "https://example.com/so", text="chromium sandbox docker root fix", comments=3),
                       Q, NOW)
    evidence.assign_ids([good, other])
    v = evidence.verdict([good, other])
    assert v["answerable"] is True and v["confidence"] == "high"
    assert v["best_id"] == "E1" and v["sources"] == ["github", "stackoverflow"]
    assert v["citeable"] >= 2


def test_one_source_only_is_moderate_and_says_so():
    a = _item("Playwright Chromium sandbox in Docker as root", "chromium sandbox docker root")
    b = _item("Playwright sandbox: Chromium as root in Docker", "chromium sandbox docker root")
    evidence.assign_ids([a, b])
    v = evidence.verdict([a, b])
    assert v["answerable"] is True and v["confidence"] == "moderate"
    assert "one source type" in v["reason"]


@pytest.fixture
def fake_readers(monkeypatch):
    from sourcerouter import engine
    from sourcerouter import rerank
    monkeypatch.delenv("SOURCEROUTER_LLM_KEY", raising=False)
    monkeypatch.setattr(rerank, "enabled", lambda: False)

    def make(items):
        def read(query, limit=6):
            return ReaderResult("github", list(items))
        return read

    def install(github_items, so_items):
        monkeypatch.setitem(engine.READERS, "github", make(github_items))
        monkeypatch.setitem(engine.READERS, "stackoverflow", make(so_items))
        monkeypatch.setitem(engine.READERS, "hn", make([]))
        monkeypatch.setitem(engine.READERS, "reddit", make([]))
        monkeypatch.setitem(engine.READERS, "web", make([]))
        monkeypatch.setitem(engine.READERS, "youtube", make([]))
        monkeypatch.setitem(engine.READERS, "social", make([]))
    return install


def test_engine_output_is_citable_end_to_end(fake_readers):
    from sourcerouter import engine
    hit = Item("github", "Playwright Chromium sandbox error in Docker as root",
               "https://github.com/x/y/issues/1",
               text="no usable sandbox in docker as root; chromium needs --no-sandbox",
               created_ts=NOW - 86400)
    fake_readers([hit], [])
    res = engine.research(Q, sources=["github", "stackoverflow"], use_memory=False)
    assert res["verdict"]["answerable"] is True
    assert res["evidence"] and res["evidence"][0]["id"] == "E1"
    assert res["citation_instructions"]
    md = engine.render_markdown(res)
    assert "E1" in md and "How to answer" in md


def test_an_unanswerable_question_is_distinguishable_end_to_end(fake_readers):
    from sourcerouter import engine
    junk = Item("github", "Osaka Gas USA", "https://example.com/gas", text="energy procurement")
    fake_readers([junk], [junk])
    res = engine.research(Q, sources=["github", "stackoverflow"], use_memory=False)
    assert res["verdict"]["answerable"] is False
    assert res["evidence"] == []
    assert "do not answer" in engine.render_markdown(res)
