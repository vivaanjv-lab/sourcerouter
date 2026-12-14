from __future__ import annotations
from concurrent.futures import ThreadPoolExecutor
from . import router, trust, memory, rerank, evidence, disagree
from .trust import keywords
from .readers import READERS


def research(question: str, sources: list[str] | None = None, per_source: int = 6, use_memory: bool = True,
             top: int = 8, deep: bool = True, routed: bool = False) -> dict:
    """Research a question. `sources` restricts the readers; `routed=True` also stops the fallback to
    the next planned sources, so a caller that knows which sources suit the question pays only for
    those. The default stays broad on purpose: a stranger should get evidence, not an empty page."""
    boost = {}
    if use_memory:
        try:
            qt = router.classify(question)
            boost = memory.boosts(qt)
        except Exception:
            boost = {}
    qtype, plan = router.route(question, boost)
    if sources:
        plan = [(s, "requested by caller") for s in sources if s in READERS]
    # try planned sources; if some are skipped/failed, fall back to the next routed ones
    fallback = [s for s, _ in router.ROUTES["general"] + router.ROUTES[qtype] if s not in [p[0] for p in plan]]
    names = [p[0] for p in plan]
    with ThreadPoolExecutor(max_workers=4) as ex:
        results = list(ex.map(lambda n: READERS[n](keywords(question), per_source), names))
    skipped = {r.source: r.skipped for r in results if r.skipped}
    errors = {r.source: r.error for r in results if r.error}
    notes = {r.source: r.note for r in results if r.note}
    used_fallback = []
    if not sources and not routed:
        for fb in fallback:
            if len([r for r in results if r.items]) >= 2:
                break
            if fb in names or fb == "social":
                continue
            r = READERS[fb](keywords(question), per_source)
            names.append(fb); used_fallback.append(fb); results.append(r)
            if r.skipped: skipped[r.source] = r.skipped
            if r.error: errors[r.source] = r.error
            if r.note: notes[r.source] = r.note
    items = []
    for r in results:
        for it in r.items:
            items.append(trust.score_item(it, question))
        if use_memory and (r.items):
            try:
                memory.record(qtype, r.source, len(r.items), sum(i.trust for i in r.items) / len(r.items))
            except Exception:
                pass
    items = [i for i in items if i.trust >= 0.3 and i.extra.get('overlap', 1) >= 0.34]
    seen, uniq = set(), []
    for i in sorted(items, key=lambda i: -i.trust):
        k = i.url.split('#')[0].rstrip('/')
        if k not in seen:
            seen.add(k); uniq.append(i)
    items = uniq
    rerank_note = ""
    if rerank.enabled():
        items, rerank_note = rerank.rerank(question, items[:15])
    shown = evidence.assign_ids(items[:top])
    judge_fn = None
    disagreements, dmethod = [], "heuristic"
    if len(shown) >= 2:
        if rerank.enabled():
            # With a key the model reads what each result claims, which is the only way to find the
            # contradictions that are not phrased as opposition words. Snippets are enough for it,
            # so the deep reads are skipped and the latency goes to the model instead.
            pairs = disagree.model_find(shown, question)
            if pairs is None:
                disagreements, dmethod = disagree.analyse(shown, question)
                dmethod = "heuristic (the model call failed)"
            else:
                disagreements, dmethod = disagree.from_model(pairs), "model"
        elif deep:
            read = disagree.deepen(shown)
            if read:
                notes["disagreement"] = (f"read the text behind {read} result(s) to check whether the sources "
                                         "actually disagree; snippets alone are headlines")
            disagreements, dmethod = disagree.analyse(shown, question)
    cc = trust.cross_check(shown)
    if disagreements:
        cc["disagreement"] = True
        cc["notes"].append(f"{len(disagreements)} topic(s) where sources take opposite positions; "
                            "both sides are listed under disagreements.")
    return {
        "question": question,
        "question_type": qtype,
        "routing": [{"source": s, "why": w} for s, w in plan],
        "routing_mode": "restricted by caller" if sources else ("routed, no fallback" if routed else "routed with fallback"),
        "fallback_sources_added": used_fallback,
        "verdict": evidence.verdict(shown, errors, skipped),
        "citation_instructions": evidence.HOW_TO_ANSWER,
        "evidence": [evidence.record(i) for i in shown],
        "disagreements": disagreements,
        "disagreement_method": (f"model ({rerank.model_name()})" if dmethod == "model" else dmethod),
        "cross_check": cc,
        "could_not_read": errors,
        "skipped": skipped,
        "notes": notes,
        "rerank": rerank_note or "off (no SOURCEROUTER_LLM_KEY)",
        "note": "Trust scores are heuristics (0-1) with reasons in trust_reason. Verify before acting on anything important.",
    }


def _why(notes: list, limit: int = 4) -> list:
    """The reasons shown for one result. The relevance line and any cap are never dropped: they are
    what explains the number, and a popularity note is not worth the space instead."""
    key = [n for n in notes if "relevance" in n or "capped" in n][:2]
    rest = [n for n in notes if n not in key][: max(0, limit - len(key))]
    return rest + key


def render_markdown(res: dict) -> str:
    v = res.get("verdict") or {}
    L = [f"# {res['question']}", f"Type: **{res['question_type']}**", ""]
    L.append(f"**Can this be answered from what was read?** "
             f"{'yes' if v.get('answerable') else 'no'} (confidence {v.get('confidence', 'none')}): {v.get('reason', '')}")
    L += ["", "## How to answer"]
    L += [res.get("citation_instructions") or evidence.HOW_TO_ANSWER]
    L += ["", "## Routing"]
    for r in res["routing"]:
        L.append(f"- {r['source']}: {r['why']}")
    if res["fallback_sources_added"]:
        L.append(f"- fallback added: {', '.join(res['fallback_sources_added'])}")
    L += ["", "## Evidence (highest trust first)"]
    for e in res["evidence"]:
        flags = f" [{' '.join(e['flags'])}]" if e.get("flags") else ""
        L.append(f"- **{e['id']}** [{e['source']}] {e['title']} (trust {e['trust']:.2f}){flags}\n"
                 f"  {e['url']}\n"
                 f"  why: {'; '.join(_why(e['trust_notes']))}")
    cc = res["cross_check"]
    if res.get("disagreements"):
        L += ["", "## Sources disagree",
              f"_Method: {res.get('disagreement_method', 'heuristic')}. Give both sides in the answer; do not pick one silently._"]
        for d in res["disagreements"]:
            L.append(f"### {d['topic']}")
            if d.get("why"):
                L.append(f"_{d['why']}_")
            for side in d["sides"]:
                label = {"negative": "one side: it does not work / do not use it",
                         "positive": "the other side: it works / use it"}.get(side["claim"], side["claim"])
                L.append(f"- {label}" + (f" ({', '.join(side['signals'])})" if side["signals"] and side["claim"] in ("negative", "positive") else "") + ":")
                for x in side["items"]:
                    L.append(f"  - {x['id']} [{x['source']}] {x['title']} (trust {x['trust']:.2f}) {x['url']}")
    L += ["", "## Cross-check", f"Sources: {', '.join(cc['sources_used']) or 'none'}"]
    L += [f"- {n}" for n in cc["notes"]]
    for k in ("for", "against"):
        for x in cc.get(k, []):
            L.append(f"  - {k}: {x['title']} ({x['source']}) {x['url']}")
    if res["could_not_read"]:
        L += ["", "## Couldn't read"] + [f"- {k}: {v}" for k, v in res["could_not_read"].items()]
    if res.get("notes"):
        L += ["", "## How a source was read"] + [f"- {k}: {v}" for k, v in res["notes"].items()]
    if res["skipped"]:
        L += ["", "## Skipped"] + [f"- {k}: {v}" for k, v in res["skipped"].items()]
    L += ["", f"LLM re-rank: {res['rerank']}", f"_{res['note']}_"]
    return "\n".join(L)
