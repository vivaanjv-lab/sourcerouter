"""The eval set is the only thing that says whether a change helped, so it is checked like code.

These tests do not touch the network: they hold the shape of the cases (twenty, unique, real
questions, gradeable expectations) and the grading logic itself, including that a run which answers an
unanswerable question fails.
"""
import json
import pathlib
import sys

EVALS = pathlib.Path(__file__).resolve().parent.parent / "evals"
sys.path.insert(0, str(EVALS))

import run as evalrun  # noqa: E402


def test_twenty_unique_gradeable_cases():
    cases = evalrun.load_cases()
    assert len(cases) == 20
    assert len({c["id"] for c in cases}) == 20
    for c in cases:
        assert len(c["question"].split()) >= 3, c["question"]
        assert c["expect"]["type"] in ("code", "troubleshoot", "opinion", "news", "research", "general")
        if c["expect"]["answerable"]:
            assert c["expect"]["sources"], c["id"]
            assert c["expect"]["terms"], c["id"]
        else:
            assert c["expect"]["sources"] == [], c["id"]


def test_both_unanswerable_cases_are_present():
    cases = evalrun.load_cases()
    assert sum(1 for c in cases if not c["expect"]["answerable"]) == 2


def _res(qtype="code", items=(), verdict=None):
    ev = [{"source": s, "title": t, "snippet": x} for s, t, x in items]
    out = {"question_type": qtype, "evidence": ev}
    if verdict:
        out["verdict"] = verdict
    return out


def test_a_full_house_passes():
    case = {"id": "x", "question": "q", "expect": {"type": "code", "sources": ["github"],
                                                   "terms": ["sandbox"], "answerable": True}}
    res = _res("code", [("github", "Chromium sandbox in Docker", "no usable sandbox")],
               {"answerable": True, "reason": "ok"})
    assert all(ok for _, ok, _ in evalrun.grade(res, case))


def test_the_wrong_source_fails_the_source_check():
    case = {"id": "x", "question": "q", "expect": {"type": "code", "sources": ["stackoverflow"],
                                                   "terms": ["sandbox"], "answerable": True}}
    res = _res("code", [("github", "Chromium sandbox", "sandbox")], {"answerable": True, "reason": "ok"})
    checks = {c: ok for c, ok, _ in evalrun.grade(res, case)}
    assert checks["source"] is False and checks["terms"] is True


def test_answering_an_unanswerable_question_fails():
    case = {"id": "x", "question": "q", "expect": {"type": "general", "sources": [], "terms": [],
                                                   "answerable": False}}
    answered = _res("general", [("web", "something", "something")], {"answerable": True, "reason": "ok"})
    assert not all(ok for _, ok, _ in evalrun.grade(answered, case))
    refused = _res("general", [], {"answerable": False, "reason": "no source returned a result"})
    assert all(ok for _, ok, _ in evalrun.grade(refused, case))


def test_an_older_build_without_a_verdict_still_scores():
    case = {"id": "x", "question": "q", "expect": {"type": "code", "sources": ["github"],
                                                   "terms": ["sandbox"], "answerable": True}}
    old = _res("code", [("github", "Chromium sandbox", "sandbox")])       # no verdict key at all
    assert evalrun.verdict_of(old)["answerable"] is True
    assert all(ok for _, ok, _ in evalrun.grade(old, case))
