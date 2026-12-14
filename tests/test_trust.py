"""Trust scores are a claim the user reads, so relevance has to gate them.

Measured 2026-12-15: a Show HN post about background task queues ranked next to a real uv-vs-pip
answer because it contained the question's words, and the Playwright-in-Docker question put
failsafe-security/artex (an AI pentester) on top with 0.576.
"""
import time

from sourcerouter.models import Item
from sourcerouter.trust import score_item

NOW = time.time()
UV_Q = "Is uv actually faster than pip for installing Python packages, or is that benchmark outdated?"
SB_Q = "How do I fix the No usable sandbox error when running Playwright Chromium in Docker as root?"


def _relevance_notes(it):
    return [n for n in it.trust_notes if "relevance" in n or "capped" in n]


def test_a_loose_match_is_capped_however_popular_it_is():
    loose = Item("hn", "Show HN: Pq, background tasks in Python", "u", text="python queue",
                 score=900, comments=300, created_ts=NOW - 3600)
    it = score_item(loose, UV_Q, NOW)
    assert it.trust <= 0.30
    assert any("capped" in n for n in it.trust_notes)


def test_an_item_that_matches_nothing_is_capped_lower_still():
    it = score_item(Item("hn", "Osaka Gas USA", "u", text="energy procurement", score=500,
                         comments=90, created_ts=NOW - 3600), UV_Q, NOW)
    assert it.trust <= 0.20
    assert any("0%" in n for n in it.trust_notes)


def test_an_answer_outranks_a_loose_match():
    answer = Item("web", "uv vs pip: managing Python packages", "u1",
                  text="uv is faster than pip for installing packages")
    loose = Item("hn", "Show HN: Pq, background tasks in Python", "u2", text="python queue",
                 score=900, comments=300, created_ts=NOW - 3600)
    assert score_item(answer, UV_Q, NOW).trust > score_item(loose, UV_Q, NOW).trust


def test_the_note_names_what_it_matched():
    it = score_item(Item("github", "Turn Chromium's sandbox on (Playwright launches it with --no-sandbox)",
                         "u", text="chromium sandbox in docker"), SB_Q, NOW)
    notes = " ".join(it.trust_notes)
    assert "relevance" in notes and "Playwright" in notes


def test_question_stopwords_do_not_count_as_relevance():
    it = score_item(Item("web", "A page about the weather", "u", text="is than the"), UV_Q, NOW)
    notes = " ".join(it.trust_notes)
    assert "0% of the question's terms" in notes


def test_a_full_match_keeps_its_popularity_credit():
    full = Item("github", "uv", "u", text="uv is a Python package manager, a faster pip",
                score=40000, comments=10, created_ts=NOW - 86400)
    it = score_item(full, UV_Q, NOW)
    assert it.trust > 0.30 and not any("capped" in n for n in it.trust_notes)


def test_the_reported_reasons_never_drop_the_cap():
    from sourcerouter.engine import _why
    notes = ["+0.20 community score 900", "+0.06 discussion", "+0.08 recent (<6 months)",
             "+0.04 cites evidence", "-0.02 relevance (43% of the question's terms)",
             "capped at 0.30: it covers 43% of the question's terms"]
    shown = _why(notes)
    assert len(shown) <= 4
    assert any("capped" in n for n in shown) and any("relevance" in n for n in shown)
