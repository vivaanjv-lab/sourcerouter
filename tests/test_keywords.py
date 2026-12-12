"""Keyword extraction for search APIs. A natural question must reduce to the terms that actually
match: nouns, proper nouns and version numbers, without the question scaffolding or weak verbs.

The bug this pins down (2026-12-12): "what happened with the Postgres 18 release" reached HN's
API as "happened Postgres 18 release" and returned 0 results, while "Postgres 18" returned 9.
"""
import os
import pytest

from sourcerouter.trust import keywords
from sourcerouter.readers import hn


def test_drops_question_scaffolding_and_weak_verb():
    assert keywords("what happened with the Postgres 18 release").lower() == "postgres 18"


def test_drops_light_verbs_around_a_topic():
    assert keywords("how does postgres handle json columns").lower() == "postgres json columns"


def test_drops_news_scaffolding():
    assert keywords("what is the latest news about rust async").lower() == "rust async"


def test_keeps_comparison_nouns():
    assert keywords("is playwright better than selenium").lower() == "playwright selenium"


def test_keeps_version_numbers_and_symbols():
    out = keywords("how do I upgrade to python 3.12 with pip")
    assert "3.12" in out and "python" in out and "pip" in out
    assert "c++" in keywords("what is the best c++ profiler")
    assert "18" in keywords("postgres 18")


def test_never_returns_an_empty_query():
    assert keywords("what is it").strip()
    assert keywords("how do i").strip()


def test_natural_phrasings_stay_short():
    for q, must_keep in [
        ("can someone tell me why docker build fails", "docker"),
        ("what's the difference between uv and pip", "uv"),
        ("has anyone tried the new sqlite jsonb support", "sqlite"),
    ]:
        out = keywords(q)
        assert must_keep in out.lower()
        assert len(out.split()) <= 4


@pytest.mark.skipif(os.environ.get("SOURCEROUTER_LIVE") != "1", reason="live network check")
def test_live_hn_finds_results_for_the_reported_question():
    res = hn.read(keywords("what happened with the Postgres 18 release"), 5)
    assert res.items, res.error
