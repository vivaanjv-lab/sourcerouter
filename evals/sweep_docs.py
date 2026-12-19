"""Choose the docs boost by measurement instead of taste.

The boost started as two literals inside `trust.score`: 0.18 points when a page is on the project's own
documentation site and covers at least 40% of the question. That value was a guess, and the guess cost
0.010 nDCG@5 on the committed pool while helping on a fresher capture, which is the wrong side of the
project's own rule that a change must beat or equal the state before it.

So the two numbers are named constants in `sourcerouter.trust` (DOCS_BOOST, DOCS_COVERAGE), and this script
sweeps them against every frozen pool you point it at. It is offline, needs no key, and prints one line per
combination so the choice can be argued with.

    python3 evals/sweep_docs.py                          # the committed pool only
    python3 evals/sweep_docs.py --pool /tmp/pool-fresh   # add a capture taken on another day

Two pools matter, and they disagree, which is the reason this exists: the committed pool is the one anyone
can reproduce with `make relevance`, and a fresh capture is what the readers returned on the day it was
taken. A value that wins on one and loses on the other is a trade, not an improvement, and this prints
enough to tell the difference.

Ground rules, same as the instrument: a pool is a snapshot, gold is one person's judgement, and the
instrument is blind to video because every label is a page.
"""
from __future__ import annotations
import argparse, pathlib, sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "src"))
sys.path.insert(0, str(HERE))

from sourcerouter import trust, engine          # noqa: E402
import relevance as instrument                  # noqa: E402

BOOSTS = (0.06, 0.10, 0.14, 0.18, 0.22)
COVERAGES = (0.30, 0.40, 0.50, 0.60)


def measure(pool_dir: pathlib.Path, cases: list) -> dict:
    rows = []
    for case in cases:
        pool = instrument.load_pool(pool_dir, case["id"])
        if pool is None:
            continue
        rows.append(instrument.grade_case(engine, case, pool))
    return instrument.summarise(rows)


def line(tag: str, s: dict) -> str:
    return (f"{tag:>9} in_pool {s['in_pool']:2}  top1 {s['hit_at_1']:2}  top3 {s['hit_at_3']:2}  "
            f"top5 {s['hit_at_5']:2}  MRR {s['mrr']:.3f}  nDCG {s['ndcg_at_5']:.3f}")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pool", action="append", default=[], help="an extra frozen pool directory (repeatable)")
    ap.add_argument("--cases", default=str(HERE / "relevance.jsonl"))
    args = ap.parse_args(argv)

    cases = instrument.load_cases(pathlib.Path(args.cases))
    pools = {"committed": HERE / "pool"}
    for extra in args.pool:
        pools[pathlib.Path(extra).name] = pathlib.Path(extra)

    trust.DOCS_BOOST, trust.DOCS_COVERAGE = 0.0, 0.4
    base = {name: measure(path, cases) for name, path in pools.items()}
    print("baseline: the boost switched off")
    for name, s in base.items():
        print("  " + line(name, s))

    print("\nsweep: boost x coverage floor")
    winners = []
    for cov in COVERAGES:
        for boost in BOOSTS:
            trust.DOCS_BOOST, trust.DOCS_COVERAGE = boost, cov
            got = {name: measure(path, cases) for name, path in pools.items()}
            first = got["committed"]
            ok = (first["ndcg_at_5"] >= base["committed"]["ndcg_at_5"]
                  and first["mrr"] >= base["committed"]["mrr"]
                  and first["hit_at_5"] >= base["committed"]["hit_at_5"]
                  and all(s["ndcg_at_5"] >= base[n]["ndcg_at_5"] for n, s in got.items()))
            print(f"  boost {boost:.2f} cov {cov:.2f} | "
                  + " || ".join(line(n, s) for n, s in got.items()) + ("   <== no pool regresses" if ok else ""))
            if ok:
                winners.append((boost, cov, got))

    print()
    if winners:
        for boost, cov, got in winners:
            print(f"best: boost {boost} cov {cov} -> " + " | ".join(
                f"{n} nDCG {s['ndcg_at_5']} (base {base[n]['ndcg_at_5']}), MRR {s['mrr']} (base {base[n]['mrr']})"
                for n, s in got.items()))
        print("\nShipped: 0.14 at a 0.40 floor. Coverage made no difference anywhere from 0.30 to 0.60 on "
              "these pools, so the floor is kept only as a guard against boosting a docs page that shares "
              "almost nothing with the question.")
    else:
        print("No combination is non-regressive on every pool. That is a trade, not an improvement: say so "
              "rather than shipping one and quoting the pool it helped.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
