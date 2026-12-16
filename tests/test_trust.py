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


def test_a_term_that_only_appears_in_site_furniture_does_not_count():
    """A page that says 'we use cookies' and 'subscribe to our newsletter' and mentions the product once
    in a nav bar is not about the question."""
    furniture = Item("web", "Acme shop", "u1",
                     text="We use cookies. Subscribe to our newsletter. Privacy policy. "
                          "Playwright and Docker are mentioned once in the menu.")
    real = Item("web", "Playwright Chromium sandbox in Docker as root", "u2",
                text="The sandbox fails in Docker as root; run with --no-sandbox.")
    a = score_item(furniture, SB_Q, NOW)
    b = score_item(real, SB_Q, NOW)
    assert b.trust > a.trust
    assert any("in the title" in n for n in b.trust_notes)


def test_the_reason_separates_title_matches_from_body_matches():
    it = score_item(Item("web", "Playwright sandbox", "u",
                         text="docker root chromium sandbox explained"), SB_Q, NOW)
    note = next(n for n in it.trust_notes if "relevance" in n)
    assert "in the title" in note and "in the body" in note


def test_a_stack_overflow_question_with_no_answers_is_not_evidence():
    """Measured 2026-12-16: the shown list for "how to reduce Docker image size for Python apps" carried
    "Reducing docker image size: multistage build or other suggestions" at rank 3 - a question with no
    answers at all - above the accepted answer that does exist."""
    from sourcerouter.trust import score_item
    import time
    q = "how to reduce Docker image size for Python apps"
    unanswered = score_item(Item("stackoverflow", "Reducing docker image size: multistage build or other suggestions",
                                 "https://stackoverflow.com/questions/1/x",
                                 text="how to reduce docker image size for python apps multistage", comments=0,
                                 extra={"accepted": False}), q, time.time())
    answered = score_item(Item("stackoverflow", "Optimizing docker image size",
                               "https://stackoverflow.com/questions/2/y",
                               text="how to reduce docker image size for python apps multistage", comments=2,
                               extra={"accepted": True}), q, time.time())
    assert any("no answers" in n for n in unanswered.trust_notes)
    assert unanswered.trust < answered.trust


def test_the_web_fallback_question_is_not_penalised_for_a_count_it_does_not_have():
    from sourcerouter.trust import score_item
    import time
    it = score_item(Item("stackoverflow", "Optimizing docker image size", "https://stackoverflow.com/questions/3/z",
                         text="how to reduce docker image size for python apps multistage", comments=0,
                         extra={"via": "web search on stackoverflow.com (API quota exhausted)"}),
                    "how to reduce Docker image size for Python apps", time.time())
    assert not any("no answers" in n for n in it.trust_notes)


def test_a_documentation_page_outranks_a_thread_that_shares_the_question():
    """Measured 2026-12-16: for the eslint, playwright-sandbox and kubernetes questions the docs page that
    answers the question was in the pool and never shown, behind issues and threads that mention the same
    words."""
    from sourcerouter.trust import score_item
    import time
    q = "eslint flat config error on upgrade"
    docs = score_item(Item("web", "Configuration Migration Guide - ESLint",
                           "https://eslint.org/docs/latest/use/configure/migration-guide",
                           text="eslint flat config migration guide for the new configuration", comments=0), q, time.time())
    issue = score_item(Item("github", "Upgrade: ESLint v9 flat config",
                            "https://github.com/some/repo/issues/1077",
                            text="eslint flat config upgrade task in our repo", comments=0), q, time.time())
    assert any("documentation page" in n for n in docs.trust_notes)
    assert docs.trust > issue.trust
