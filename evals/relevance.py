"""Does the evidence actually contain the answer, and where? A deterministic relevance instrument.

Why this exists. The graded eval (`run.py`) checks routing, answerability, source type and whether the
question's terms appear in the top five. All four can be true of a list that does not answer the
question: "uv" and "pip" both appear in "Show HN: Pyscn - a Python code quality analyzer". The quality
eval (`quality.py`) asks a model for a 0-3 score, which is coarse and costs a call per case. Neither
could see a relevance change, so a change could not be argued for or against with a number.

What this measures instead: for each question, a person has written down the page that actually answers
it, with a phrase from the answer and a note on how that was checked (`relevance.jsonl`). The reader
pool for every question is frozen on disk (`pool/`), so the run is offline, takes about a second and
gives the same number every time. The ranker is the checkout's own `engine.rank`, so this grades the
code that ships, not a copy of it.

Two numbers come out of it, and they fail in different places:

  - `in pool`  - did the readers bring the answer back at all? A ranking change cannot fix a miss here;
                 only routing, the query sent to a source, or a reader can.
  - `hit@k`    - did the answer survive scoring and make the shown list, at k=1, 3 and 5? This is the
                 ranker's number.

`MRR` and `nDCG@5` are over the cases whose gold is in the pool, so they grade ordering rather than
retrieval. A case whose gold never arrived counts as a miss in `hit@k`, because a reader that does not
see the answer is not helped by a good ranker.

    python evals/relevance.py                       # this checkout, against the frozen pool
    python evals/relevance.py --src /tmp/before/src # a different checkout (the "before" number)
    python evals/relevance.py --pool /tmp/pool-after --tag relevance-after

Ground rules, so the number means something:

  - the pool is a snapshot. It says what the sources returned on the capture date, not what they will
    return tomorrow; re-capture (`evals/capture.py`) and re-label rather than trusting an old pool.
  - gold is a person's judgment about which page answers the question, written down with its evidence
    and open to disagreement. Two questions are absent on purpose: q19 and q20 are unanswerable by
    design (run.py grades them on refusing), and q06 was left out because no page in its pool states a
    Python answer, so there was nothing defensible to point at.
  - it cannot see a better answer that no source returned. That is what `in pool` is for.
  - every gold label is a page, so the instrument is blind to video. A YouTube result can be the best
    evidence on an opinion question and it will never match a gold URL; read the shown lists in the
    report next to the numbers when the change touches the video reader or the routing that includes it.
  - the pool is captured live, and a source's results change hour to hour: measured 2026-12-16, the
    same web queries returned the eslint migration guide and the Rust-vs-Go comparisons in one capture
    and reddit.com pages in the next, which moved the pool rate by four cases with no code change. Two
    captures on the same day are a range, not a number.
"""
from __future__ import annotations

import argparse
import json
import math
import pathlib
import re
import sys
import time

HERE = pathlib.Path(__file__).resolve().parent
if str(HERE) not in sys.path:          # the shared loader sits next to this script
    sys.path.insert(0, str(HERE))
from _checkout import load, loaded  # noqa: E402

TOP = 5


def url_key(url: str) -> str:
    """Two links are the same page when they point at the same document, whatever the scheme, the
    www, the tracking query or the trailing slash. A Stack Overflow question is keyed by its id, so a
    slug change or an answer anchor does not break a label."""
    u = (url or "").strip()
    m = re.search(r"stackoverflow\.com/questions/(\d+)", u)
    if m:
        return f"so:{m.group(1)}"
    u = re.sub(r"^https?://", "", u.lower())
    u = re.sub(r"^www\.", "", u)
    u = re.split(r"[?#]", u)[0].rstrip("/")
    return u


def load_cases(path: pathlib.Path = None) -> list:
    path = path or (HERE / "relevance.jsonl")
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def load_pool(pool_dir: pathlib.Path, case_id: str) -> dict | None:
    path = pool_dir / f"{case_id}.json"
    if not path.exists():
        return None
    return json.loads(path.read_text())


def to_items(pool: dict) -> list:
    from sourcerouter.models import Item
    return [Item(source=i.get("source", ""), title=i.get("title", ""), url=i.get("url", ""),
                 text=i.get("text", ""), author=i.get("author", ""), created_ts=i.get("created_ts"),
                 score=i.get("score", 0) or 0, comments=i.get("comments", 0) or 0,
                 extra=i.get("extra") or {})
            for i in pool.get("items") or []]


def grade_case(engine, case: dict, pool: dict, top: int = TOP) -> dict:
    """One case: where the gold landed in the pool, and where it landed in the shown list."""
    items = to_items(pool)
    ranked = engine.rank(items, case["question"], top)
    shown = ranked["shown"]
    gold = {url_key(g["url"]): g for g in case["gold"]}
    pool_rank = {}
    for n, it in enumerate(items, 1):
        k = url_key(it.url)
        if k in gold and k not in pool_rank:
            pool_rank[k] = n
    shown_rank = {}
    for n, it in enumerate(shown, 1):
        k = url_key(it.url)
        if k in gold and k not in shown_rank:
            shown_rank[k] = n
    gains = [gold[url_key(it.url)]["grade"] if url_key(it.url) in gold else 0 for it in shown]
    dcg = sum(g / math.log2(n + 1) for n, g in enumerate(gains, 1))
    ideal = sorted((g["grade"] for g in case["gold"]), reverse=True)[:top]
    idcg = sum(g / math.log2(n + 1) for n, g in enumerate(ideal, 1))
    best = min(shown_rank.values()) if shown_rank else 0
    capped = sum(1 for it in shown if any("capped" in n for n in it.trust_notes))
    on_topic = {url_key(u) for u in case.get("on_topic") or []}
    has_topic = "on_topic" in case and case["on_topic"] is not None
    on_topic_shown = sum(1 for it in shown if url_key(it.url) in on_topic) if has_topic else None
    return {
        "id": case["id"], "question": case["question"], "graded": bool(case["gold"]),
        "on_topic_pool": len(on_topic), "on_topic_shown": on_topic_shown,
        "precision": (round(on_topic_shown / len(shown), 2) if (has_topic and shown) else None),
        "capped": capped, "capped_share": round(capped / len(shown), 2) if shown else 0.0,
        "in_pool": bool(pool_rank), "pool_size": len(items),
        "pool_rank": min(pool_rank.values()) if pool_rank else 0,
        "shown_rank": best, "ndcg": round(dcg / idcg, 3) if idcg else 0.0,
        "shown": [{"rank": n, "source": it.source, "title": it.title, "url": it.url,
                   "trust": it.trust, "gold": url_key(it.url) in gold} for n, it in enumerate(shown, 1)],
        "dropped": ranked["duplicates_collapsed"] + ranked["comments_folded"],
    }


def summarise(rows: list, top: int = TOP) -> dict:
    """Accuracy over the cases with a labelled answer, and the noise floor over every case.

    The two answer different questions. Accuracy needs a page a person can name. The noise floor does
    not, so a vague question with no answer page can still be measured: it counts how much of the shown
    list the tool itself has already flagged as covering too little of the question to be evidence. A
    list made of those is the failure a reader sees, whatever the right answer would have been."""
    graded = [r for r in rows if r.get("graded", True)]
    n = len(graded)
    with_gold = [r for r in graded if r["in_pool"]]
    hits = {k: sum(1 for r in graded if 0 < r["shown_rank"] <= k) for k in (1, 3, top)}
    mrr = (sum(1.0 / r["shown_rank"] for r in with_gold if r["shown_rank"]) / len(with_gold)) if with_gold else 0.0
    ndcg = (sum(r["ndcg"] for r in with_gold) / len(with_gold)) if with_gold else 0.0
    capped = sum(r.get("capped", 0) for r in rows)
    items = sum(len(r.get("shown") or []) for r in rows)
    topic_rows = [r for r in rows if r.get("precision") is not None]
    precision = (round(sum(r["precision"] for r in topic_rows) / len(topic_rows), 3) if topic_rows else None)
    return {
        "cases": n, "vague_cases": len(rows) - n, "in_pool": len(with_gold),
        "pool_rate": round(len(with_gold) / n, 3) if n else 0.0,
        "precision_at_5": precision, "precision_cases": len(topic_rows),
        "on_topic_pool": sum(r.get("on_topic_pool", 0) for r in topic_rows),
        "on_topic_shown": sum(r.get("on_topic_shown") or 0 for r in topic_rows),
        "capped_items": capped, "shown_items": items,
        "capped_share": round(capped / items, 3) if items else 0.0,
        "cases_half_capped": sum(1 for r in rows if r.get("capped_share", 0) >= 0.5),
        "hit_at_1": hits[1], "hit_at_3": hits[3], "hit_at_5": hits[top],
        "hit_at_1_rate": round(hits[1] / n, 3) if n else 0.0,
        "hit_at_3_rate": round(hits[3] / n, 3) if n else 0.0,
        "hit_at_5_rate": round(hits[top] / n, 3) if n else 0.0,
        "mrr": round(mrr, 3), "ndcg_at_5": round(ndcg, 3),
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default="", help="path to a different checkout's src/ (the before number)")
    ap.add_argument("--pool", default=str(HERE / "pool"), help="directory of frozen pools")
    ap.add_argument("--cases", default=str(HERE / "relevance.jsonl"))
    ap.add_argument("--tag", default="relevance")
    ap.add_argument("--out", default=str(HERE / "reports"))
    ap.add_argument("--top", type=int, default=TOP)
    args = ap.parse_args(argv)
    engine, _ = load(args.src)          # --src decides the code, and it is applied before the import

    cases = load_cases(pathlib.Path(args.cases))
    pool_dir = pathlib.Path(args.pool)
    rows, missing = [], []
    for case in cases:
        pool = load_pool(pool_dir, case["id"])
        if pool is None:
            missing.append(case["id"])
            continue
        rows.append(grade_case(engine, case, pool, args.top))
    summary = summarise(rows, args.top)
    out = pathlib.Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    payload = {"summary": summary, "pool": str(pool_dir), "missing_pools": missing,
               "ran_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), **loaded(), "rows": rows}
    (out / f"{args.tag}.json").write_text(json.dumps(payload, indent=1))

    L = [f"# relevance: {args.tag}", "",
         f"Frozen pool: `{pool_dir}`. {summary['cases']} questions with the page that answers each one "
         f"labelled by hand in `evals/relevance.jsonl`, and {summary['vague_cases']} vague ones with no such "
         f"page, graded on noise only.", "",
         f"Graded code: `{payload['src']}` (sourcerouter {payload['version']}).", "",
         "| measure | result | what it grades |", "|---|---|---|",
         f"| answer in the pool | {summary['in_pool']}/{summary['cases']} ({summary['pool_rate']:.0%}) | the readers and the query they were sent |",
         f"| answer in the shown top 1 | {summary['hit_at_1']}/{summary['cases']} | the ranker |",
         f"| answer in the shown top 3 | {summary['hit_at_3']}/{summary['cases']} | the ranker |",
         f"| answer in the shown top {args.top} | {summary['hit_at_5']}/{summary['cases']} | the ranker |",
         f"| MRR (gold in pool) | {summary['mrr']} | ordering, among cases the readers found |",
         f"| nDCG@{args.top} (gold in pool) | {summary['ndcg_at_5']} | ordering with graded labels |",
         f"| shown items the tool itself capped as too thin | {summary['capped_items']}/{summary['shown_items']} "
         f"({summary['capped_share']:.0%}), and {summary['cases_half_capped']} case(s) where that is half the list or more "
         f"| the noise floor, over every case including the vague ones |",
         (f"| top-5 results that are on the question's subject | {summary['on_topic_shown']}/{5 * summary['precision_cases']} "
          f"(precision {summary['precision_at_5']}) over {summary['precision_cases']} vague questions "
          f"| whether the list is about the question, with no answer page needed |"
          if summary.get("precision_at_5") is not None else "|"), "",
         "A case whose answer never reached the pool counts as a miss in the top-k rows: a ranker cannot "
         "show what the readers did not bring back. Read the two rows together, not the top-k row alone.",
         "",
         "| id | answer in pool | rank shown | nDCG | capped | top of the shown list |", "|---|---|---|---|---|---|"]
    for r in rows:
        top_item = r["shown"][0] if r["shown"] else None
        where = (f"#{r['shown_rank']}" if r["shown_rank"] else ("in pool, not shown" if r["in_pool"] else "not in pool"))
        inpool = "yes" if r["in_pool"] else "**no**"
        if not r["graded"]:
            where, inpool = "(no answer page)", "-"
        if r.get("precision") is not None:
            where = f"on topic {r['on_topic_shown']}/{len(r['shown'])}"
        first = f"[{top_item['source']}] {top_item['title'][:64]}" if top_item else "(nothing shown)"
        L.append(f"| {r['id']} | {inpool} | {where} | {r['ndcg']:.2f} | {r['capped']}/{len(r['shown'])} | {first} |")
    if missing:
        L += ["", "No frozen pool for: " + ", ".join(missing) + " (run `evals/capture.py`)."]
    (out / f"{args.tag}.md").write_text("\n".join(L) + "\n")

    print(f"{summary['in_pool']}/{summary['cases']} answers in pool | top1 {summary['hit_at_1']} | "
          f"top3 {summary['hit_at_3']} | top{args.top} {summary['hit_at_5']} | MRR {summary['mrr']} | "
          f"nDCG@{args.top} {summary['ndcg_at_5']} | capped {summary['capped_items']}/{summary['shown_items']}")
    for r in rows:
        where = "-" if not r["graded"] else (f"#{r['shown_rank']}" if r["shown_rank"] else ("pool-only" if r["in_pool"] else "NOT IN POOL"))
        print(f"  {r['id']} {where:<12} nDCG {r['ndcg']:.2f}")
    print(f"code: {payload['src']} (sourcerouter {payload['version']})")
    print(f"report: {out / (args.tag + '.md')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
