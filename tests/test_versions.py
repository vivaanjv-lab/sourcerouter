"""An answer about the wrong version is worse than no answer.

Both directions matter and both are tested: a result about an older version of the thing the question
names must be marked and moved down, and a result about the version asked about (or a current one)
must not be touched. A penalty that fires on everything is not awareness, it is noise.
"""
import time

from sourcerouter import versions
from sourcerouter.models import Item
from sourcerouter.trust import score_item

NOW = time.time()
Q313 = "How do I use the new REPL in Python 3.13?"


def _it(title, text="", **kw):
    kw.setdefault("created_ts", NOW - 86400)
    return Item("stackoverflow", title, "https://example.com/q", text=text, **kw)


def test_a_named_version_in_the_question_is_read():
    assert versions.from_question(Q313) == [{"product": "Python", "version": "3.13"}]
    assert versions.from_question("Is React 19 stable yet?") == [{"product": "React", "version": "19"}]
    assert versions.from_question("how do I pin v2.1 of the tool") == []


def test_a_bare_number_in_a_question_is_not_a_version():
    assert versions.from_question("3 reasons to use uv instead of pip") == []
    assert versions.from_question("how do I install the package") == []


def test_versions_are_read_from_titles_urls_and_bodies():
    got = versions.mentions("Python 3.12 and Playwright 1.49.1 with node v22.5 in /r/x")
    assert {"product": "Python", "version": "3.12"} in got
    assert {"product": "Playwright", "version": "1.49.1"} in got


def test_an_older_version_is_marked_and_moved_down():
    old = score_item(_it("Python 3.8 asyncio REPL notes", "the repl in python 3.8"), Q313, NOW)
    new = score_item(_it("Python 3.13 REPL notes", "the repl in python 3.13"), Q313, NOW)
    assert "version_mismatch" in old.flags
    assert old.versions["flags"] == ["version_mismatch"]
    assert any("3.8" in n and "3.13" in n for n in old.trust_notes)
    assert new.flags == [] or "version_mismatch" not in new.flags
    assert old.trust < new.trust


def test_the_version_asked_about_gets_a_credit_not_a_penalty():
    it = score_item(_it("Python 3.13 REPL", "python 3.13 has a new repl"), Q313, NOW)
    assert not it.flags
    assert any("names the version asked about" in n for n in it.trust_notes)


def test_a_result_with_no_version_is_left_alone():
    plain = _it("How to start the interactive REPL", "type python to start the repl")
    plain_q = score_item(plain, "How do I start the Python REPL?", NOW)
    assert plain_q.flags == []
    assert not any("version" in n for n in plain_q.trust_notes)


def test_a_result_about_another_product_is_not_a_version_mismatch():
    it = score_item(_it("Node 18 REPL", "node 18 has a repl"), Q313, NOW)
    assert it.flags == []


def test_an_old_result_is_stale_when_the_question_asks_what_is_current():
    stale = score_item(_it("Next.js 9 routing (2019)", "pages router basics"), "What is the latest Next.js routing?", NOW)
    fresh = score_item(_it("Next.js 15 routing (2026)", "app router basics"), "What is the latest Next.js routing?", NOW)
    assert "stale" in stale.flags
    assert "stale" not in fresh.flags
    assert stale.trust < fresh.trust


def test_age_alone_does_not_mark_a_result_stale_without_a_current_question():
    old_ts = NOW - 86400 * 365 * 4
    it = score_item(_it("What is a monad", "a monad is a monoid in the category of endofunctors",
                        created_ts=old_ts), "What is a monad?", NOW)
    assert "stale" not in it.flags


def test_the_evidence_record_carries_the_version_detail():
    from sourcerouter import evidence
    it = score_item(_it("Python 3.8 REPL", "python 3.8 repl"), Q313, NOW)
    evidence.assign_ids([it])
    rec = evidence.record(it)
    assert rec["flags"] == ["version_mismatch"]
    assert rec["versions"]["asked"] == ["Python 3.13"]
    assert rec["versions"]["item"] == ["Python 3.8"]


def test_a_version_is_anchored_to_the_product_name():
    assert versions.product_versions("upgrading Python 3.13 is easy", "Python") == ["3.13"]
    assert versions.product_versions("Python is at 3.13 now", "Python") == ["3.13"]
    assert versions.product_versions("Python (3.13) release notes", "Python") == ["3.13"]
    assert versions.product_versions("see page 3.13 of the manual", "Python") == []
    assert versions.product_versions("Node 22 and Python 3.13", "Python") == ["3.13"]


def test_a_page_number_is_not_a_version_on_the_item_side():
    # the question names Python 3.13; the item mentions "3.13" only as a page number
    it = score_item(_it("Pandas guide", "turn to page 3.13 for the table of contents"), Q313, NOW)
    assert it.flags == []
    assert it.versions["item"] == []


def test_a_bare_version_is_only_reported_with_a_v():
    got = versions.mentions("use v2.1 or 3.13 depending on the page")
    assert {"product": "", "version": "2.1"} in got
    assert {"product": "", "version": "3.13"} not in got


def test_the_shapes_dev_content_uses_are_read():
    assert versions.product_versions("Python 3.13", "Python") == ["3.13"]              # major.minor
    assert versions.product_versions("Playwright v1.49.1", "Playwright") == ["1.49.1"]  # semver with v
    assert versions.product_versions("Node release 22 is out", "Node") == ["22"]       # release N
    assert versions.product_versions("uv 0.4.0 released", "uv") == ["0.4.0"]


def test_the_things_that_look_like_versions_and_are_not():
    assert versions.product_versions("see Python page 3.13", "Python") == []
    assert versions.product_versions("Python costs $3.13 per seat", "Python") == []
    assert versions.product_versions("Python 2026 roadmap", "Python") == []
    assert versions.product_versions("Python issue #1234", "Python") == []
    assert versions.product_versions("Python 2026-12-15 release notes", "Python") == []
    assert versions.product_versions("Python on 192.168.1.1", "Python") == []


def test_a_release_number_anchored_to_another_product_is_not_ours():
    assert versions.product_versions("Node release 22, Python 3.13", "Python") == ["3.13"]
