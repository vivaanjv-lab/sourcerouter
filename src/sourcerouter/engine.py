from __future__ import annotations
from concurrent.futures import ThreadPoolExecutor
from . import router, trust, memory, rerank, evidence
from .trust import keywords
from .readers import READERS


def research(question: str, sources: list[str] | None = None, per_source: int = 6, use_memory: bool = True, top: int = 8) -> dict:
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
    if not sources:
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
    return {
        "question": question,
        "question_type": qtype,
        "routing": [{"source": s, "why": w} for s, w in plan],
        "fallback_sources_added": used_fallback,
        "verdict": evidence.verdict(shown, errors, skipped),
        "citation_instructions": evidence.HOW_TO_ANSWER,
        "evidence": [evidence.record(i) for i in shown],
        "cross_check": trust.cross_check(shown),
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
