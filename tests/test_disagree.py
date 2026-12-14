"""Sources that disagree have to be shown disagreeing, with both sides named.

The old behaviour ranked one above the other and said nothing, so a user reading the answer got one
side of a live argument. These tests hold the grouping, the "same topic" requirement, the ids in the
report, and the optional model check that throws out a pair a model calls compatible.
"""
import time

from sourcerouter import disagree, evidence
from sourcerouter.models import Item
from sourcerouter.trust import score_item

NOW = time.time()
Q = "Does Playwright's Chromium sandbox work when running in Docker as root?"


def _scored(title, text, source="github", url="https://example.com/x"):
    return score_item(Item(source, title, url, text=text, created_ts=NOW - 86400), Q, NOW)


def test_opposite_positions_on_the_same_topic_are_reported_with_ids():
    no = _scored("Playwright Chromium sandbox in Docker as root",
                 "The Chromium sandbox does not work in Docker as root; avoid it and run with --no-sandbox instead.",
                 "github", "https://github.com/a/b/issues/1")
    yes = _scored("Playwright Chromium sandbox in Docker as root",
                  "Chromium sandbox works fine in Docker as root on Playwright 1.49; this setup is recommended.",
                  "stackoverflow", "https://stackoverflow.com/q/2")
    evidence.assign_ids([no, yes])
    out, method = disagree.analyse([no, yes], Q)
    assert len(out) == 1, out
    d = out[0]
    assert method == "heuristic" and d["method"] == "heuristic"
    sides = {s["claim"]: s for s in d["sides"]}
    assert [x["id"] for x in sides["negative"]["items"]] == ["E1"]
    assert [x["id"] for x in sides["positive"]["items"]] == ["E2"]
    assert sides["negative"]["signals"] and sides["positive"]["signals"]
    assert "does not work" in " ".join(sides["negative"]["signals"]) or \
           "avoid" in " ".join(sides["negative"]["signals"])


def test_agreement_on_the_same_topic_is_not_a_disagreement():
    a = _scored("Playwright Chromium sandbox in Docker as root",
                "Chromium sandbox works fine in Docker as root; recommended with --no-sandbox.")
    b = _scored("Playwright Chromium sandbox in Docker as root",
                "Chromium sandbox works in Docker as root; this is the supported setup.", "hn")
    evidence.assign_ids([a, b])
    out, _ = disagree.analyse([a, b], Q)
    assert out == []


def test_different_topics_are_not_a_disagreement():
    a = _scored("Playwright Chromium sandbox in Docker as root",
                "Chromium sandbox does not work in Docker as root; avoid it.")
    b = _scored("pandas SettingWithCopyWarning copy",
                "The pandas warning works fine after you use .copy(); recommended.", "stackoverflow")
    evidence.assign_ids([a, b])
    out, _ = disagree.analyse([a, b], Q)
    assert out == []


def test_mixed_language_inside_one_item_does_not_pick_a_side():
    both = _scored("Playwright Chromium sandbox in Docker as root",
                   "The Chromium sandbox does not work in Docker as root on 1.40, but it works on 1.49.")
    pos = _scored("Playwright Chromium sandbox in Docker as root",
                  "Chromium sandbox works fine in Docker as root; recommended.", "hn")
    evidence.assign_ids([both, pos])
    out, _ = disagree.analyse([both, pos], Q)
    assert out == []


def test_the_model_can_throw_out_a_pair_it_calls_compatible():
    no = _scored("Playwright Chromium sandbox in Docker as root",
                 "Chromium sandbox does not work in Docker as root; avoid it.")
    yes = _scored("Playwright Chromium sandbox in Docker as root",
                  "Chromium sandbox works fine in Docker as root; recommended.", "hn")
    evidence.assign_ids([no, yes])
    out, method = disagree.analyse([no, yes], Q, judge_fn=lambda a, b: "compatible")
    assert out == [] and "model" in method
    out2, method2 = disagree.analyse([no, yes], Q, judge_fn=lambda a, b: "contradict")
    assert out2 and out2[0]["method"] == "model" and "model" in method2
    out3, _ = disagree.analyse([no, yes], Q, judge_fn=lambda a, b: "unclear")
    assert out3 and out3[0]["method"].startswith("heuristic")


def test_judge_parses_a_word_and_survives_a_bad_reply():
    a, b = Item("github", "t", "u1", text="x"), Item("hn", "t2", "u2", text="y")
    assert disagree.judge(Q, a, b, caller=lambda p: "CONTRADICT") == "contradict"
    assert disagree.judge(Q, a, b, caller=lambda p: "I think it is compatible, mostly") == "compatible"
    assert disagree.judge(Q, a, b, caller=lambda p: "no idea") == "unclear"

    def boom(p):
        raise RuntimeError("network")
    assert disagree.judge(Q, a, b, caller=boom) == "error"


def test_markdown_shows_both_sides_with_ids():
    from sourcerouter import engine
    no = _scored("Playwright Chromium sandbox in Docker as root",
                 "Chromium sandbox does not work in Docker as root; avoid it.")
    yes = _scored("Playwright Chromium sandbox in Docker as root",
                  "Chromium sandbox works fine in Docker as root; recommended.", "hn")
    evidence.assign_ids([no, yes])
    out, method = disagree.analyse([no, yes], Q)
    md = engine.render_markdown({"question": Q, "question_type": "code", "routing": [],
                                 "fallback_sources_added": [],
                                 "evidence": [evidence.record(no), evidence.record(yes)],
                                 "disagreements": out, "disagreement_method": method,
                                 "cross_check": {"sources_used": ["github", "hn"], "notes": []},
                                 "could_not_read": {}, "skipped": {}, "notes": {},
                                 "rerank": "off", "note": "n"})
    assert "Sources disagree" in md and "E1" in md and "E2" in md
    assert "heuristic" in md


def test_the_model_can_find_pairs_the_words_miss():
    a = _scored("Bun is ready for production", "We run Bun in production and it works fine; recommended.")
    b = _scored("Bun is not ready for production", "Bun falls over under load; avoid it in production.", "web")
    evidence.assign_ids([a, b])
    reply = '[{"a": "E1", "b": "E2", "topic": "whether Bun is ready", "why": "one says it works, one says it falls over"}]'
    pairs = disagree.model_find([a, b], Q, caller=lambda p: reply)
    assert pairs and pairs[0]["a"].id == "E1" and pairs[0]["b"].id == "E2"
    entries = disagree.from_model(pairs)
    assert entries[0]["method"] == "model" and entries[0]["why"]
    assert [s["items"][0]["id"] for s in entries[0]["sides"]] == ["E1", "E2"]


def test_model_find_refuses_ids_it_was_not_given_and_survives_junk():
    a, b = _scored("A", "x"), _scored("B", "y")
    evidence.assign_ids([a, b])
    assert disagree.model_find([a, b], Q, caller=lambda p: '[{"a": "E9", "b": "E1"}]') == []
    assert disagree.model_find([a, b], Q, caller=lambda p: '[{"a": "E1", "b": "E1"}]') == []
    assert disagree.model_find([a, b], Q, caller=lambda p: "no json here") is None
    assert disagree.model_find([a, b], Q, caller=lambda p: "[[[") is None

    def boom(p):
        raise RuntimeError("503")
    assert disagree.model_find([a, b], Q, caller=boom) is None


def test_deepen_reads_threads_and_ignores_failures():
    from sourcerouter.models import Item
    items = [Item("hn", "t1", "https://news.ycombinator.com/item?id=1"),
             Item("github", "t2", "https://github.com/a/b/issues/1"),
             Item("web", "t3", "https://example.com/x")]
    for n, i in enumerate(items, 1):
        i.id = f"E{n}"

    def fake(url):
        if "github" in url:
            raise RuntimeError("rate limited")
        return {"ok": True, "content": "a thread saying this does not work in Docker"}
    read = disagree.deepen(items, fetcher=fake)
    assert read == 1                      # hn only: github raised, web is not a deep source
    assert "does not work" in items[0].text
    assert items[1].text == "" and items[2].text == ""
