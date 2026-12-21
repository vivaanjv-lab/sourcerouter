"""Graded eval: twenty real developer questions, run against the live sources, scored per question.

Three proof questions could not measure whether a change helped. This can: every case declares what
a good run looks like - the question type the router should pick, whether the evidence should be
answerable at all, which source types should appear, and which terms the top results should mention -
and the runner reports the checks that failed, per question and overall.

The expected answers are deliberately things a real source can be checked against: "a Docker
permission error should be answered from Stack Overflow or GitHub", not "the answer is sudo usermod".
The runner never asserts on wording, so it does not decay as pages are edited, and it does not reward
the tool for agreeing with itself.

    python evals/run.py                     # heuristic only, no key needed
    python evals/run.py --tag rerank        # with whatever SOURCEROUTER_LLM_* config is in force
    python evals/run.py --src /tmp/old/src  # score a different checkout (the "before" number)
    python evals/run.py --limit 5           # a quick pass

Two of the twenty are unanswerable on purpose (a flag and a product that do not exist). A tool that
answers them anyway is failing, so they are scored on refusing and saying why.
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

CASES = HERE / "questions.jsonl"
TOP_N = 5


def load_cases(path: pathlib.Path = CASES) -> list:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def verdict_of(res: dict) -> dict:
    """The verdict, or one derived from the evidence for a checkout that predates it (the baseline)."""
    v = res.get("verdict") or {}
    if "answerable" in v:
        return v
    ev = res.get("evidence") or []
    return {"answerable": bool(ev), "confidence": "n/a", "reason": "derived from evidence (older build)"}


def grade(res: dict, case: dict) -> list:
    """[(check, ok, detail)]. A case passes only when every check passes."""
    exp = case["expect"]
    v = verdict_of(res)
    ev = res.get("evidence") or []
    top = ev[:TOP_N]
    checks = [("type", res.get("question_type") == exp["type"],
               f"{res.get('question_type')} (wanted {exp['type']})")]
    if exp["answerable"]:
        checks.append(("answerable", bool(v.get("answerable")), str(v.get("answerable"))))
        sources = sorted({e.get("source", "") for e in top})
        checks.append(("source", bool(set(exp["sources"]) & set(sources)),
                       f"{','.join(sources) or 'none'} (wanted one of {','.join(exp['sources'])})"))
        terms = [t.lower() for t in exp["terms"]]
        hit = any(all(t in f"{e.get('title', '')} {e.get('snippet', '')}".lower() for t in terms) for e in top)
        checks.append(("terms", hit, "+".join(terms)))
    else:
        checks.append(("refuses", not v.get("answerable"), str(v.get("answerable"))))
        checks.append(("says_why", bool(v.get("reason")), (v.get("reason") or "")[:70]))
    return checks


def unavailable(res: dict) -> set:
    """Source types the tool reported it could not read. A failure caused by one of these is the
    network, not the tool, so the case is reported as skipped rather than counted as a pass or a fail:
    Stack Overflow's anonymous quota (429) and DuckDuckGo's challenges are ordinary events."""
    return set((res.get("could_not_read") or {}).keys()) | set((res.get("skipped") or {}).keys())


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", default="heuristic", help="name for the report files")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--src", default="", help="path to a different checkout's src/ (for a baseline run)")
    ap.add_argument("--cases", default=str(CASES))
    ap.add_argument("--out", default=str(HERE / "reports"))
    args = ap.parse_args(argv)
    engine, rerank = load(args.src)     # --src decides the code, and it is applied before the import

    cases = load_cases(pathlib.Path(args.cases))
    if args.limit:
        cases = cases[: args.limit]
    rows = []
    for case in cases:
        started = time.time()
        try:
            res = engine.research(case["question"], use_memory=False)
        except Exception as e:                                   # a crash is a failed case, not a crash
            res = {"question_type": "", "evidence": [], "error": f"{type(e).__name__}: {e}"}
        checks = grade(res, case)
        passed = all(c[1] for c in checks)
        blocked = unavailable(res) & set(case["expect"]["sources"])
        status = "pass" if passed else ("skip" if blocked else "fail")
        rows.append({"id": case["id"], "question": case["question"], "status": status,
                     "skipped_because": sorted(blocked) if status == "skip" else [],
                     "passed": passed,
                     "checks": [{"check": c, "ok": o, "detail": d} for c, o, d in checks],
                     "evidence": len(res.get("evidence") or []),
                     "verdict": verdict_of(res), "secs": round(time.time() - started, 1),
                     "error": res.get("error", "")})
        print(f"{status.upper()} {case['id']} {rows[-1]['secs']:>5}s "
              f"{('(source unavailable: ' + ','.join(sorted(blocked)) + ')') if status == 'skip' else ''}"
              f"{'' if passed else ' ' + str([c['check'] + ': ' + c['detail'] for c in rows[-1]['checks'] if not c['ok']])}")

    graded = [r for r in rows if r["status"] != "skip"]
    passed = sum(1 for r in graded if r["passed"])
    skipped = [r for r in rows if r["status"] == "skip"]
    checks = [(c["check"], c["ok"]) for r in rows for c in r["checks"]]
    by_check = {}
    for name, ok in checks:
        t, p = by_check.get(name, (0, 0))
        by_check[name] = (t + 1, p + (1 if ok else 0))
    summary = {"tag": args.tag, "cases": len(rows), "passed": passed, "skipped": len(skipped),
               "pass_rate": round(passed / len(graded), 3) if graded else 0.0,
               "per_check": {k: f"{p}/{t}" for k, (t, p) in by_check.items()},
               "model": rerank.model_name() if rerank.enabled() else "off (heuristic only)",
               "ran_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), **loaded()}
    out = pathlib.Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / f"{args.tag}.json").write_text(json.dumps({"summary": summary, "rows": rows}, indent=1))
    lines = [f"# eval: {args.tag}", "", f"{passed}/{len(graded)} graded questions passed "
             f"({summary['pass_rate']:.0%}); {len(skipped)} skipped because a source was unavailable; "
             f"model: {summary['model']}", "",
             f"graded code: `{summary['src']}` (sourcerouter {summary['version']})", "",
             f"Per check: " + ", ".join(f"{k} {v}" for k, v in summary["per_check"].items()), "",
             "| id | result | type | evidence | failed checks |", "|---|---|---|---|---|"]
    for r in rows:
        failed = "; ".join(f"{c['check']}: {c['detail']}" for c in r["checks"] if not c["ok"]) or "-"
        if r["status"] == "skip":
            failed = f"source unavailable: {','.join(r['skipped_because'])}"
        lines.append(f"| {r['id']} | {r['status'].upper()} | {r['checks'][0]['detail'].split(' ')[0]} "
                     f"| {r['evidence']} | {failed} |")
    (out / f"{args.tag}.md").write_text("\n".join(lines) + "\n")
    if skipped:
        print("\nskipped = a source the case needs was unavailable (quota, challenge or a refused route), "
              "not a pass and not a failure; the report says which.")
    print(f"\n{passed}/{len(graded)} graded passed ({summary['pass_rate']:.0%}), {len(skipped)} skipped | "
          + ", ".join(f"{k} {v}" for k, v in summary["per_check"].items()))
    print(f"code: {summary['src']} (sourcerouter {summary['version']})")
    print(f"report: {out / (args.tag + '.md')}")
    return 0 if passed == len(graded) else 1


if __name__ == "__main__":
    raise SystemExit(main())
