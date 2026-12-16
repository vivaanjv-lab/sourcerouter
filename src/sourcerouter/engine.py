from __future__ import annotations
import re
from concurrent.futures import ThreadPoolExecutor
from . import router, trust, memory, rerank, evidence, disagree
from .trust import keywords
from .readers import READERS


def gather(question: str, sources: list[str] | None = None, per_source: int = 6, use_memory: bool = True,
           routed: bool = False) -> dict:
    """Read the sources for one question and hand back every raw item, unscored and unfiltered.

    Split out of research() so the ranking path can be measured on its own. A ranking change is only
    worth anything if the right page is in the pool and the ranker moves it up; when reading and
    ranking are one function, an eval can only measure the two together, live, against sources whose
    availability changes hour to hour (evals/relevance.py freezes a pool and grades the ranker).
    """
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
    # Try the planned sources; if too few of them come back with anything, widen to the next routed
    # ones and then to every reader, in a fixed order. Measured 2026-12-15: "FastAPI background tasks vs
    # Celery" routed to reddit, hn and web, hn had nothing and reddit was refused at that moment, so the
    # answer came from one source type - the plan had no source left to widen to, because for an opinion
    # question every routed source is already in the plan.
    planned = [p[0] for p in plan]
    widen = [s for s, _ in router.ROUTES[qtype] + router.ROUTES["general"]]
    widen += ["github", "stackoverflow", "web", "hn", "reddit"]
    fallback = []
    for s in widen:
        if s not in planned and s not in fallback:
            fallback.append(s)
    names = [p[0] for p in plan]
    # Reddit is asked when the router planned it for this question, or when a Reddit route has already
    # returned something in this process. It is not added as an extra fallback otherwise, and the routes
    # it does try are cheap after the first question because a refusal is remembered (see readers/reddit):
    # measured 2026-12-16, Reddit was 10.5 s of an 11.8 s run before that memory existed and 1.0 s of a
    # 5.2 s run after.
    from .readers import reddit as _reddit
    reddit_worth = "reddit" in names or _reddit.known_good()
    with ThreadPoolExecutor(max_workers=4) as ex:
        results = list(ex.map(lambda n: READERS[n](keywords(question), per_source), names))
    skipped = {r.source: r.skipped for r in results if r.skipped}
    errors = {r.source: r.error for r in results if r.error}
    notes = {r.source: r.note for r in results if r.note}
    gaps = {r.source: r.gaps for r in results if r.gaps}
    used_fallback = []
    if not sources and not routed:
        filled = 0
        for fb in fallback:
            if not _needs_widening(results, filled):
                break
            if fb in names or fb == "social":
                continue
            if fb == "reddit" and not reddit_worth:
                continue
            r = READERS[fb](keywords(question), per_source)
            names.append(fb); used_fallback.append(fb); results.append(r)
            if r.items:
                filled += 1
            if r.skipped: skipped[r.source] = r.skipped
            if r.error: errors[r.source] = r.error
            if r.note: notes[r.source] = r.note
            if r.gaps: gaps[r.source] = r.gaps
    return {"qtype": qtype, "plan": plan, "results": results, "items": [it for r in results for it in r.items],
            "skipped": skipped, "errors": errors, "notes": notes, "gaps": gaps,
            "fallback": used_fallback}


def _needs_widening(results: list, filled: int) -> bool:
    """Whether the plan has a hole a source outside it should fill.

    The old rule was "fewer than two routed sources answered", which is blind to the case that matters:
    three routed sources, one of them comes back empty, two answer - so the run keeps a two-source answer
    and never tries the fourth source that was next in line for the question type. Measured 2026-12-15
    on an opinion question where Reddit was refused: reddit returned nothing, hn and web returned weak
    keyword matches, and YouTube - the fourth source for an opinion question - never ran, though it was
    the one with real evidence on the question.

    So a hole is either a plan that could not fill two sources at all, or a routed source that came back
    empty. `filled` counts the fallbacks that have answered so far: one answer closes one hole, and the
    loop stops as soon as the holes are closed.
    """
    answered = len([r for r in results if r.items])
    empty = len([r for r in results if not r.items])
    if answered < 2:
        return True
    return empty - filled >= 1


def rank(items: list, question: str, top: int = 8) -> dict:
    """Score a pool of raw items and choose the ones shown, in order.

    This is the whole ranking path and nothing else: trust scoring, the relevance floor, duplicate
    and comment-family collapse, the optional model re-rank, and the per-source cap. `gather()` is
    what puts items in the pool; `rank()` decides what a reader sees. Keeping them apart is what lets
    evals/relevance.py hold the pool fixed and measure only the decision.
    """
    items = list(items)
    for it in items:
        trust.score_item(it, question)
    scored = list(items)
    items = [i for i in items if i.trust >= 0.3 and i.extra.get('overlap', 1) >= 0.34]
    seen, uniq = set(), []
    for i in sorted(items, key=lambda i: -i.trust):
        k = i.url.split('#')[0].rstrip('/')
        if k not in seen:
            seen.add(k); uniq.append(i)
    items, collapsed = _collapse_near_duplicates(uniq)
    items, folded = _collapse_comment_families(items)
    rerank_note = ""
    if rerank.enabled():
        items, rerank_note = rerank.rerank(question, items[:15])
    shown = evidence.assign_ids(_mix_sources(items, top))
    return {"shown": shown, "scored": scored, "duplicates_collapsed": collapsed,
            "comments_folded": folded, "rerank_note": rerank_note}


def research(question: str, sources: list[str] | None = None, per_source: int = 6, use_memory: bool = True,
             top: int = 8, deep: bool = True, routed: bool = False) -> dict:
    """Research a question. `sources` restricts the readers; `routed=True` also stops the fallback to
    the next planned sources, so a caller that knows which sources suit the question pays only for
    those. The default stays broad on purpose: a stranger should get evidence, not an empty page."""
    got = gather(question, sources, per_source, use_memory, routed)
    qtype, plan = got["qtype"], got["plan"]
    results, skipped, errors, notes = got["results"], got["skipped"], got["errors"], got["notes"]
    gaps = got["gaps"]
    used_fallback = got["fallback"]
    ranked = rank(got["items"], question, top)
    if use_memory:
        by_source = {}
        for i in ranked["scored"]:
            by_source.setdefault(i.source, []).append(i.trust)
        for source, trusts in by_source.items():
            try:
                memory.record(qtype, source, len(trusts), sum(trusts) / len(trusts))
            except Exception:
                pass
    shown, collapsed, folded = ranked["shown"], ranked["duplicates_collapsed"], ranked["comments_folded"]
    rerank_note = ranked["rerank_note"]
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
    plan_wrong = _plan_verdict(plan, results, used_fallback, shown)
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
        "plan_wrong": plan_wrong,
        "duplicates_collapsed": collapsed,
        "comments_folded": folded,
        "verdict": evidence.verdict(shown, errors, skipped, question=question, gaps=gaps,
                                    tried=[r.source for r in results]),
        "citation_instructions": evidence.HOW_TO_ANSWER,
        "evidence": [evidence.record(i) for i in shown],
        "disagreements": disagreements,
        "disagreement_method": (f"model ({rerank.model_name()})" if dmethod == "model" else dmethod),
        "cross_check": cc,
        "could_not_read": errors,
        "skipped": skipped,
        "notes": notes,
        "not_covered": gaps,
        "rerank": rerank_note or "off (no SOURCEROUTER_LLM_KEY)",
        "note": "Trust scores are heuristics (0-1) with reasons in trust_reason. Verify before acting on anything important.",
    }


TWO_PART = ("co.uk", "org.uk", "ac.uk", "com.au", "co.jp", "com.br", "co.in", "com.cn", "co.za")


def _title_key(title: str) -> list:
    return [w for w in re.findall(r"[a-z0-9]+", (title or "").lower()) if len(w) >= 3]


def _domain(url: str) -> str:
    """The registrable domain, near enough: the last two labels, plus a known two-part suffix."""
    host = re.sub(r"^https?://", "", (url or "").lower()).split("/")[0].split(":")[0]
    labels = [x for x in host.split(".") if x]
    if len(labels) >= 3 and ".".join(labels[-2:]) in TWO_PART:
        return ".".join(labels[-3:])
    return ".".join(labels[-2:])


def _same_page(a, b, jaccard_floor: float = 0.5) -> bool:
    """Two results are the same page when their titles are nearly the same words, or when the same
    site published both under titles that open the same way."""
    ta, tb = _title_key(a.title), _title_key(b.title)
    if not ta or not tb:
        return False
    inter = len(set(ta) & set(tb))
    union = len(set(ta) | set(tb))
    jac = inter / union if union else 0.0
    if jac >= 0.85:
        return True
    if ta[:4] == tb[:4] and len(ta) >= 4:          # the same headline, continued
        return True
    small, big = (set(ta), set(tb)) if len(ta) <= len(tb) else (set(tb), set(ta))
    if len(small) >= 4 and inter / len(small) >= 0.9:   # the same headline plus a tagline
        return True
    if _domain(a.url) == _domain(b.url) and jac >= jaccard_floor:
        return True
    if (_domain(a.url) == _domain(b.url) and len(a.text) >= 60
            and a.text[:120] == b.text[:120]):
        return True
    return False


def _collapse_near_duplicates(items: list) -> tuple[list, int]:
    """Keep one copy of a result that is the same page under a slightly different title.

    Measured 2026-12-15: "Should I use Poetry or pip-tools" came back as the Poetry homepage six times
    ("Poetry: Dependency Management for Python", "Poetry - Python dependency management and packaging",
    "... made easy"), and the same happens to every project's landing page. One page cannot be six
    pieces of evidence, and it pushes the real results off the list. The rules are in _same_page: the
    same registrable domain with a shared title vocabulary, a headline that continues the same four
    words, an identical opening of the body, or near-identical titles on different hosts.

    Thread comments are exempt: "Comment on: X" items are different people saying different things
    about one page, which is exactly what the disagreement check needs.
    """
    kept, seen, collapsed = [], [], 0
    for it in items:
        if (it.title or "").startswith("Comment on:"):
            kept.append(it)
            continue
        # compare against everything already seen, including the copies dropped: the third copy of a
        # page often looks more like the second (also dropped) than like the first.
        if any(_same_page(it, k) for k in seen):
            collapsed += 1
            seen.append(it)
            continue
        kept.append(it)
        seen.append(it)
    return kept, collapsed


PER_SOURCE_CAP = 3      # one source may take at most this many of the shown results


def _mix_sources(items: list, top: int, per_source: int = PER_SOURCE_CAP) -> list:
    """No single source takes the whole list, when others answered too.

    Measured 2026-12-15: "FastAPI background tasks vs Celery" routed to reddit, hn and web; all three
    answered, and the top five were all web, so the report said one source type answered and a reader
    never saw the discussion. Ranking by trust alone lets a source with many similar pages crowd out a
    source with one good result, and the tool's promise is evidence from several places.

    A source past the cap is left out of the shown list rather than pushed to the bottom, because a
    list sorted by trust would put it back at the top of its own source and crowd the others out again.
    When only one source answered there is no cap: the list fills as it always did.
    """
    if len({i.source for i in items}) <= 1:
        return items[:top]
    picked, counts = [], {}
    for it in items:
        if len(picked) >= top:
            break
        if counts.get(it.source, 0) >= per_source:
            continue
        picked.append(it)
        counts[it.source] = counts.get(it.source, 0) + 1
    return sorted(picked, key=lambda i: -i.trust)


COMMENT_PREFIX = "Comment on:"


def _collapse_comment_families(items: list) -> tuple[list, int]:
    """Comments under one story are one piece of evidence, not five.

    Measured 2026-12-15: `ask "uv vs pip for CI"` returned the HN story "Uv overtakes pip in CI" and then
    four separate items all titled "Comment on: Uv overtakes pip in CI", each a different page and so
    untouched by the near-duplicate collapse. Half the list was one thread, and the four comments pushed
    the actual comparison off it.

    A comment is folded into its parent story, keeping the best-scored member of the family (the story,
    when the story is there, because the story is the citable thing). The count is reported as
    `comments_folded`, and the surviving item carries `same_thread_comments` so nothing is hidden.

    What this trades away: the disagreement check used to see the comments as separate voices. It still
    reads the thread behind the story (`disagree.deepen` fetches it), so the disagreement check is not
    blind, but a list of five comments that disagree with each other now reads as one item.
    """
    kept, seen, folded = [], {}, 0
    for it in items:
        title = (it.title or "").strip()
        is_comment = title.startswith(COMMENT_PREFIX)
        key = re.sub(r"\W+", " ", (title[len(COMMENT_PREFIX):] if is_comment else title).lower()).strip()
        if not key:
            kept.append(it)
            continue
        if key in seen:
            if is_comment:
                host = seen[key]
                host.extra["same_thread_comments"] = host.extra.get("same_thread_comments", 0) + 1
                folded += 1
                continue
            kept.append(it)
            continue
        seen[key] = it
        kept.append(it)
    return kept, folded


def _why(notes: list, limit: int = 4) -> list:
    """The reasons shown for one result. The relevance line and any cap are never dropped: they are
    what explains the number, and a popularity note is not worth the space instead."""
    key = [n for n in notes if "relevance" in n or "capped" in n][:2]
    rest = [n for n in notes if n not in key][: max(0, limit - len(key))]
    return rest + key


def _plan_verdict(plan: list, results: list, used_fallback: list, shown: list) -> str:
    """Say when the plan was wrong for the question, not only that a source came back empty.

    A source that returns nothing is a fact about the source. A run whose shown results come mostly from
    sources the plan did not include is a fact about the plan, and the calling model can only override
    the route for the next question if the response says so. Measured 2026-12-16 on his run: the plan
    was reddit, hn, web; reddit was refused, and the answer rested on keyword pages from hn and web.
    """
    if not shown:
        return ""
    planned = {s for s, _ in plan}
    empty = [r.source for r in results if r.source in planned and not r.items]
    outside = sorted({e.source for e in shown if e.source not in planned})
    from_outside = [e for e in shown if e.source not in planned]
    if not outside:
        return ""
    share = len(from_outside) / len(shown)
    if not empty and share < 0.5:
        return ""
    said = (f"{len(from_outside)} of {len(shown)} shown results came from {', '.join(outside)}, which the "
            f"plan for this question did not include")
    if empty:
        said = f"{', '.join(empty)} returned nothing and " + said
    return said + "; pass `sources=[...]` when the question does not match the route."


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
    if res.get("plan_wrong"):
        L.append(f"- **the plan was wrong for this question**: {res['plan_wrong']}")
    if res.get("duplicates_collapsed") or res.get("comments_folded"):
        L.append(f"- collapsed before ranking: {res.get('duplicates_collapsed', 0)} duplicate page(s), "
                 f"{res.get('comments_folded', 0)} comment(s) folded into their parent thread")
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
