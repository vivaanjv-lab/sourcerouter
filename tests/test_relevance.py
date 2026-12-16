"""The relevance instrument has to be trustworthy before its number means anything: gold matching that
does not depend on a slug or a tracking parameter, a rank that is the rank the caller sees, and a
summary that counts a missing answer as a miss rather than quietly dropping the case."""
import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "evals"))
sys.path.insert(0, str(HERE.parent / "src"))

import relevance  # noqa: E402
from sourcerouter import engine  # noqa: E402


def item(source, title, url, text="", score=0, comments=1):
    # comments is the answer count for Stack Overflow: a question with none is not evidence (trust.py)
    return {"source": source, "title": title, "url": url, "text": text, "score": score,
            "comments": comments, "created_ts": None, "extra": {}}


def test_url_key_treats_the_same_page_as_one():
    assert relevance.url_key("https://stackoverflow.com/questions/48957195/how-to-fix-docker") == "so:48957195"
    assert relevance.url_key("http://stackoverflow.com/questions/48957195/renamed-slug#answer-1") == "so:48957195"
    assert relevance.url_key("https://www.Example.com/a/b/") == "example.com/a/b"
    assert relevance.url_key("https://example.com/a/b?utm_source=x#frag") == "example.com/a/b"
    assert relevance.url_key("https://example.com/a/b") != relevance.url_key("https://example.com/a/c")


def _pool(tmp_path, name, items, question="docker permission denied"):
    p = tmp_path / f"{name}.json"
    p.write_text(json.dumps({"id": name, "question": question, "items": items}))
    return p


def test_gold_rank_is_the_rank_the_caller_sees(tmp_path):
    pool = {"id": "x1", "question": "docker permission denied while trying to connect to the docker daemon socket",
            "items": [item("github", "unrelated repo", "https://github.com/a/b", "nothing here"),
                      item("stackoverflow", "How to fix Docker: Permission denied",
                           "https://stackoverflow.com/questions/48957195/how-to-fix-docker-permission-denied",
                           "docker permission denied fix: sudo usermod -aG docker $USER"),
                      item("web", "another page", "https://example.com/x", "docker permission denied")]}
    case = {"id": "x1", "question": pool["question"],
            "gold": [{"url": "https://stackoverflow.com/questions/48957195/how-to-fix-docker-permission-denied",
                      "grade": 2}]}
    got = relevance.grade_case(engine, case, pool, top=5)
    assert got["in_pool"] is True
    assert got["shown_rank"] >= 1
    shown_urls = [s["url"] for s in got["shown"]]
    assert "https://stackoverflow.com/questions/48957195/how-to-fix-docker-permission-denied" in shown_urls
    # the rank reported is the position in the shown list, and the gold is flagged there
    assert got["shown"][got["shown_rank"] - 1]["gold"] is True


def test_an_answer_the_readers_never_found_is_a_miss_not_a_dropped_case(tmp_path):
    pool = {"id": "x2", "question": "eslint flat config error on upgrade",
            "items": [item("github", "some repo", "https://github.com/a/b", "eslint config"),
                      item("web", "a blog", "https://example.com/blog", "eslint flat config")]}
    case = {"id": "x2", "question": pool["question"],
            "gold": [{"url": "https://eslint.org/docs/latest/use/configure/migration-guide", "grade": 2}]}
    got = relevance.grade_case(engine, case, pool, top=5)
    assert got["in_pool"] is False and got["shown_rank"] == 0
    s = relevance.summarise([got])
    assert s["cases"] == 1 and s["in_pool"] == 0 and s["hit_at_5"] == 0 and s["mrr"] == 0.0


def test_summary_counts_ranks_and_graded_ndcg():
    rows = [
        {"in_pool": True, "shown_rank": 1, "ndcg": 1.0},
        {"in_pool": True, "shown_rank": 3, "ndcg": 0.5},
        {"in_pool": True, "shown_rank": 0, "ndcg": 0.0},
        {"in_pool": False, "shown_rank": 0, "ndcg": 0.0},
    ]
    s = relevance.summarise(rows, top=5)
    assert (s["cases"], s["in_pool"]) == (4, 3)
    assert (s["hit_at_1"], s["hit_at_3"], s["hit_at_5"]) == (1, 2, 2)
    assert s["mrr"] == round((1.0 + 1 / 3) / 3, 3)      # over the three cases the readers found
    assert s["ndcg_at_5"] == round((1.0 + 0.5) / 3, 3)


def test_a_second_grade_one_answer_still_counts():
    pool = {"id": "x3", "question": "how to reduce Docker image size for Python apps",
            "items": [item("web", "a comparison", "https://example.com/size", "docker image size multistage"),
                      item("stackoverflow", "Optimizing docker image size",
                           "https://stackoverflow.com/questions/57855557/optimizing-docker-image-size",
                           "use a multistage Docker build to cut the image size")]}
    case = {"id": "x3", "question": pool["question"],
            "gold": [{"url": "https://example.com/size", "grade": 2},
                     {"url": "https://stackoverflow.com/questions/57855557/x", "grade": 1}]}
    got = relevance.grade_case(engine, case, pool, top=5)
    assert got["shown_rank"] == 1 and got["in_pool"] is True


def test_the_instrument_runs_end_to_end_and_writes_its_report(tmp_path):
    pool = _pool(tmp_path, "x4", [
        item("stackoverflow", "Postgres query is not using index",
             "https://stackoverflow.com/questions/44436535/postgres-query-is-not-using-index",
             "postgres query index: the planner chose a sequential scan")])
    cases = tmp_path / "cases.jsonl"
    cases.write_text(json.dumps({"id": "x4", "question": "postgres query not using the index",
                                 "gold": [{"url": "https://stackoverflow.com/questions/44436535/postgres-query-is-not-using-index",
                                           "grade": 2}]}) + "\n")
    out = tmp_path / "reports"
    rc = relevance.main(["--pool", str(tmp_path), "--cases", str(cases), "--out", str(out), "--tag", "t"])
    assert rc == 0
    assert (out / "t.md").exists() and (out / "t.json").exists()
    summary = json.loads((out / "t.json").read_text())["summary"]
    assert summary["cases"] == 1 and summary["in_pool"] == 1


def test_on_topic_precision_grades_the_vague_cases_without_an_answer_page():
    """A vague question has no page to point at, so accuracy cannot be graded. What can be graded is
    whether the list is about the question at all, against a hand label of the pool."""
    pool = {"id": "v9", "question": "what is the best way to make my python script faster",
            "items": [item("web", "Python Speed / Performance Tips", "https://example.com/speed",
                           "python script performance tips"),
                      item("hn", "Show HN: A tiny status page generated by a Python script",
                           "https://example.com/tiny", "python script")]}
    case = {"id": "v9", "question": pool["question"], "gold": [],
            "on_topic": ["https://example.com/speed"]}
    got = relevance.grade_case(engine, case, pool, top=5)
    assert got["graded"] is False
    assert got["on_topic_pool"] == 1
    assert got["on_topic_shown"] in (0, 1)
    s = relevance.summarise([got])
    assert s["cases"] == 0 and s["vague_cases"] == 1          # accuracy metrics exclude it
    assert s["precision_at_5"] is not None                     # the noise metric does not
