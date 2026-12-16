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


def _partial(title, text, source="hn", trust_note="capped at 0.30"):
    it = Item(source, title, f"https://example.com/{abs(hash(title)) % 9999}", text=text)
    it.trust = 0.30
    it.trust_notes = [trust_note]
    return it


def test_a_question_that_names_several_products_is_answered_by_the_set_when_one_of_them_compares_them():
    """His run, 2026-12-16: five product names, no single page covering them, everything capped at 0.30,
    verdict NOT ANSWERABLE over evidence that between it does answer. The comparison video is the piece
    that makes the set an answer, and it has to be in a title to count."""
    q = "which AI coding agent is best for autonomous multi-step work: Claude Code, Grok or Cursor"
    items = [
        _partial("Claude Code for ERP workflows", "ai claude code agent for autonomous multi-step work"),
        _partial("Grok agents in production", "ai grok agent for autonomous multi-step work"),
        _partial("Claude Code vs Grok vs Cursor: which is best for agentic work",
                 "ai coding agent comparison for autonomous multi-step work", source="web"),
        _partial("Cursor for large codebases", "ai cursor agent for autonomous work", source="web"),
    ]
    evidence.assign_ids(items)
    v = evidence.verdict(items, question=q)
    assert v["answerable"] is True and v["assembled"] is True
    assert v["confidence"] == "moderate"
    assert "assembled from parts" in v["reason"] and "comparison" in v["reason"]
    assert v["best_id"] == "E3"


def test_the_same_set_without_a_comparison_stays_unanswered():
    q = "which AI coding agent is best for autonomous multi-step work: Claude Code, Grok or Cursor"
    items = [
        _partial("Claude Code for ERP workflows", "ai claude code agent for autonomous multi-step work"),
        _partial("Grok agents in production", "ai grok agent for autonomous multi-step work"),
        _partial("Cursor for large codebases", "ai cursor agent for autonomous work"),
    ]
    evidence.assign_ids(items)
    assert evidence.verdict(items, question=q)["answerable"] is False


def test_a_comparison_word_in_the_body_does_not_count():
    q = "which AI coding agent is best for autonomous multi-step work"
    items = [_partial("Claude Code for ERP workflows", "claude code agent autonomous multi-step work, better than spreadsheets"),
             _partial("Grok agents in production", "grok agent autonomous multi-step work, the best choice")]
    evidence.assign_ids(items)
    assert evidence.verdict(items, question=q)["answerable"] is False


def test_an_intent_ask_is_met_by_the_vocabulary_the_answers_use():
    q = "what is the best way to make my python script faster"
    items = [_partial("Profiling in Python: how to find performance bottlenecks",
                      "python script profiling performance", source="web"),
             _partial("Optimizing Python loops", "python script speed optimisation", source="web")]
    evidence.assign_ids(items)
    v = evidence.verdict(items, question=q)
    assert v["answerable"] is True and v["assembled"] is True and "performance" in v["reason"]


def test_a_question_with_nothing_to_ask_for_does_not_get_a_set_answer():
    q = "docker permission denied while trying to connect to the docker daemon socket"
    items = [_partial("Docker permission denied", "docker permission denied socket"),
             _partial("Docker daemon socket", "docker daemon socket permission")]
    evidence.assign_ids(items)
    assert evidence.verdict(items, question=q)["answerable"] is False


def test_a_quality_the_evidence_never_mentions_is_not_answered():
    """v02, 2026-12-16: "what is the best way to make my python script faster" came back ANSWERABLE with
    five pages about python scripts, none of which mentioned speed."""
    q = "what is the best way to make my python script faster"
    items = [_partial("What was your most fun/clever personal script?", "python script ideas", trust_note=""),
             _partial("How to Run a Python Script", "python script tutorial", source="web", trust_note="")]
    for i in items:
        i.trust = 0.7
    evidence.assign_ids(items)
    v = evidence.verdict(items, question=q)
    assert v["answerable"] is False and "performance" in v["reason"]


def test_a_decision_question_is_not_answered_by_pages_about_the_subject():
    """v03, 2026-12-16: "should I rewrite my side project in Rust" came back ANSWERABLE on pages about
    Rust rewrites. A decision about the asker's situation needs a page that argues about the decision."""
    q = "should I rewrite my side project in Rust"
    items = [_partial("Show HN: Han - a Korean programming language written in Rust", "rust language", trust_note=""),
             _partial("Looking for a Rust side project", "rust project ideas", trust_note="")]
    for i in items:
        i.trust = 0.7
    evidence.assign_ids(items)
    v = evidence.verdict(items, question=q)
    assert v["answerable"] is False and "advice" in v["reason"]


def test_a_comparison_is_not_refused_by_the_ask_gate():
    """One side per page is normal evidence for "X vs Y": the comparison is judged by the set-level path,
    not by requiring the word "vs" in a title."""
    q = "rust vs go for backend services"
    items = [_partial("Building backend services with Rust", "rust backend services", trust_note=""),
             _partial("Go for backend services: pros and cons", "go backend services", trust_note="")]
    for i in items:
        i.trust = 0.7
    evidence.assign_ids(items)
    assert evidence.verdict(items, question=q)["answerable"] is True
