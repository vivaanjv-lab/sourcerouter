"""Routing is a choice about where the evidence lives, and it has to be enforceable from the tool.

The default stays broad: a stranger with no judgement about sources should still get evidence. The
opt-in is for a caller that knows a version question lives in docs and GitHub, and does not want four
other readers firing for it.
"""
import time

from sourcerouter import engine, router
from sourcerouter.models import Item, ReaderResult


def test_a_comparison_is_an_opinion_question_not_a_general_one():
    assert router.classify("Is uv actually faster than pip for installing packages?") == "opinion"
    assert router.classify("Is Postgres cheaper than MySQL for this?") == "opinion"


def test_a_thing_that_is_not_being_used_is_troubleshooting():
    assert router.classify("postgres query not using the index") == "troubleshoot"
    assert router.classify("my index is not picked up by the planner") == "troubleshoot"


def test_a_version_question_routes_to_code_and_docs():
    qt, plan = router.route("how do I use the new REPL in Python 3.13")
    assert qt == "code" and [s for s, _ in plan][0] == "github"


def test_a_why_does_this_break_question_routes_to_issues_and_answers():
    qt, plan = router.route("kubernetes pod CrashLoopBackOff how to debug")
    assert qt in ("code", "troubleshoot")
    assert {"github", "stackoverflow"} & {s for s, _ in plan}


def _install(monkeypatch, calls, items_for):
    def make(name):
        def read(query, limit=6):
            calls.append(name)
            return ReaderResult(name, list(items_for.get(name, [])))
        return read
    for name in ("hn", "github", "stackoverflow", "reddit", "web", "youtube", "social"):
        monkeypatch.setitem(engine.READERS, name, make(name))


def test_routed_uses_only_the_planned_sources(monkeypatch):
    from sourcerouter import rerank
    monkeypatch.delenv("SOURCEROUTER_LLM_KEY", raising=False)
    monkeypatch.setattr(rerank, "enabled", lambda: False)
    calls = []
    hit = Item("github", "Python 3.13 REPL", "https://github.com/a/b", text="python 3.13 repl",
               created_ts=time.time() - 86400)
    _install(monkeypatch, calls, {"github": [hit]})
    engine.research("how do I use the new REPL in Python 3.13", use_memory=False, routed=True, deep=False)
    planned = [s for s, _ in router.route("how do I use the new REPL in Python 3.13")[1]]
    assert sorted(calls) == sorted(planned)


def test_the_default_still_falls_back_when_a_reader_comes_back_empty(monkeypatch):
    from sourcerouter import rerank
    monkeypatch.delenv("SOURCEROUTER_LLM_KEY", raising=False)
    monkeypatch.setattr(rerank, "enabled", lambda: False)
    calls = []
    _install(monkeypatch, calls, {})          # everything empty: the fallback has to run
    engine.research("how do I use the new REPL in Python 3.13", use_memory=False, deep=False)
    planned = [s for s, _ in router.route("how do I use the new REPL in Python 3.13")[1]]
    assert len(calls) > len(planned)


def test_the_caller_can_restrict_readers(monkeypatch):
    from sourcerouter import rerank
    monkeypatch.delenv("SOURCEROUTER_LLM_KEY", raising=False)
    monkeypatch.setattr(rerank, "enabled", lambda: False)
    calls = []
    _install(monkeypatch, calls, {})
    engine.research("anything at all", sources=["stackoverflow"], use_memory=False, deep=False)
    assert calls == ["stackoverflow"]


def test_the_response_says_which_mode_it_used(monkeypatch):
    from sourcerouter import rerank
    monkeypatch.delenv("SOURCEROUTER_LLM_KEY", raising=False)
    monkeypatch.setattr(rerank, "enabled", lambda: False)
    _install(monkeypatch, [], {})
    assert engine.research("q about python", use_memory=False, routed=True, deep=False)["routing_mode"] == "routed, no fallback"
    assert engine.research("q about python", use_memory=False, deep=False)["routing_mode"] == "routed with fallback"
    assert engine.research("q about python", sources=["web"], use_memory=False, deep=False)["routing_mode"] == "restricted by caller"


def test_an_opinion_question_runs_youtube_and_keeps_web_next_in_line():
    """YouTube needs no credentials and answers "which tool is better" with someone using the tools;
    web search answered the same question with pages that merely contain the words. So YouTube takes
    the third slot and web moves to fourth, still reachable when a routed source comes back empty."""
    qtype, plan = router.route("which AI coding agent is best for autonomous multi-step work")
    assert qtype == "opinion"
    assert [s for s, _ in plan] == ["reddit", "hn", "youtube", "web"]
    order = [s for s, _ in router.ROUTES["opinion"]]
    assert order.index("youtube") < order.index("web")


def test_the_response_says_when_the_plan_was_wrong(monkeypatch):
    """A run whose evidence came mostly from sources the plan did not include has a wrong plan, and a
    calling model can only override the route next time if the response says so."""
    from sourcerouter import rerank
    monkeypatch.delenv("SOURCEROUTER_LLM_KEY", raising=False)
    monkeypatch.setattr(rerank, "enabled", lambda: False)
    from sourcerouter.models import Item
    q = "which AI coding agent is best for autonomous multi-step work"
    calls = []
    good = Item("github", "Comparing AI coding agents in practice", "https://github.com/x/y/issues/1",
                text="ai coding agent comparison autonomous work claude grok", score=120)
    _install(monkeypatch, calls, {"github": [good]})   # a source the opinion plan does not include
    res = engine.research(q, use_memory=False, deep=False)
    assert "github" in res["plan_wrong"]
    assert "sources=[" in res["plan_wrong"]
