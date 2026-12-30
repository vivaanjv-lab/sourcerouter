"""Freeze the pool of results a question pulls, so the ranking can be graded offline.

The graded eval (`run.py`) measures routing, answerability, source type and whether the question's
terms appear in the top five. None of those can tell a ranker that put the page with the fix at
position 6 from one that put it at position 1, and every live run answers differently depending on
which sources are awake that minute (Stack Overflow's anonymous quota, DuckDuckGo's challenges).

So this script runs the readers once per question and writes exactly what came back, unfiltered and
unscored, to `evals/pool/<id>.json`. `relevance.py` then re-ranks that frozen pool with the checkout's
own ranking code, which is fast, needs no network, and gives the same number every time. Re-capture
only when you want a fresher pool, and say so in the report - a pool is a snapshot of the sources on
one day, not a permanent truth.

    python evals/capture.py                 # every case in evals/relevance.jsonl
    python evals/capture.py --ids q01,q14   # a few
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys
import time

HERE = pathlib.Path(__file__).resolve().parent
if str(HERE) not in sys.path:          # the shared loader sits next to this script
    sys.path.insert(0, str(HERE))
from _checkout import load, loaded  # noqa: E402

POOL = HERE / "pool"


def dump_item(it) -> dict:
    """Everything the ranker reads, and nothing it does not. `extra` carries the source's own
    signals (accepted answer, stars, issue state), which is what a ranking change has to work with."""
    return {"source": it.source, "title": it.title, "url": it.url, "text": it.text[:4000],
            "author": it.author, "created_ts": it.created_ts, "score": it.score,
            "comments": it.comments, "extra": it.extra}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cases", default=str(HERE / "relevance.jsonl"))
    ap.add_argument("--src", default="", help="path to a different checkout's src/ (capture with its readers)")
    ap.add_argument("--ids", default="")
    ap.add_argument("--per-source", type=int, default=6)
    ap.add_argument("--out", default=str(POOL))
    args = ap.parse_args(argv)
    engine, _ = load(args.src)          # --src decides the code, and it is applied before the import
    print(f"code: {loaded()['src']}")

    wanted = {x.strip() for x in args.ids.split(",") if x.strip()}
    cases = [json.loads(line) for line in pathlib.Path(args.cases).read_text().splitlines() if line.strip()]
    if wanted:
        cases = [c for c in cases if c["id"] in wanted]
    out = pathlib.Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    for case in cases:
        started = time.time()
        got = engine.gather(case["question"], per_source=args.per_source, use_memory=False)
        items = [dump_item(i) for i in got["items"]]
        by_source = {}
        for it in items:
            by_source[it["source"]] = by_source.get(it["source"], 0) + 1
        path = out / f"{case['id']}.json"
        path.write_text(json.dumps({
            "id": case["id"], "question": case["question"], "captured_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "question_type": got["qtype"], "routing": [s for s, _ in got["plan"]],
            "fallback": got["fallback"], "skipped": got["skipped"], "errors": got["errors"],
            "items": items}, indent=1))
        print(f"{case['id']} {len(items):>3} items {by_source} {time.time() - started:.1f}s"
              + (f"  unread: {sorted(list(got['errors']) + list(got['skipped']))}" if (got['errors'] or got['skipped']) else ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
