"""Cited evidence: a stable id per result, the fields a citation needs, and a verdict.

The tool does not write the answer, and it should not: the answer belongs in the calling model,
where the user can see it in their own words and the skill can tell it what to do. What the tool
owes that model is everything a sentence with a citation needs - an id per item, where it came
from, what in the question it matched, why it scores what it scores - plus a verdict on whether
the evidence answers the question at all.

That verdict is the other half of this module. An empty list and a list of loose matches used to
look the same from the outside: both came back as "evidence". Now they are different values, so a
model can say "the sources do not answer this" instead of answering from memory over five
irrelevant results.
"""
from __future__ import annotations

import datetime as _dt
import re

CITE_FLOOR = 0.45      # below this, an item is context, not something to put in a sentence

# The reasons worth quoting next to a number: why this item is (or is not) evidence for the
# question. Popularity and recency are already visible in the score itself.
EXPLAIN = ("relevance", "capped", "version", "stale", "disagree")


def assign_ids(items: list) -> list:
    """E1, E2, ... in ranked order. Stable for one response: the markdown and the JSON a caller
    sees carry the same ids, so a model that read the markdown can cite the JSON's items."""
    for n, it in enumerate(items, 1):
        it.id = f"E{n}"
    return items


def _published(it) -> str:
    if not it.created_ts:
        return ""
    try:
        return _dt.datetime.fromtimestamp(it.created_ts, _dt.timezone.utc).strftime("%Y-%m-%d")
    except Exception:
        return ""


def _reasons(it) -> list:
    return [n for n in it.trust_notes if any(k in n for k in EXPLAIN)]


def record(it) -> dict:
    """One evidence item, shaped for citation rather than for reading."""
    return {
        "id": it.id,
        "cite": f"[{it.id}]",
        "source": it.source,
        "title": it.title,
        "url": it.url,
        "matched_terms": list(getattr(it, "matched", []) or []),
        "trust": it.trust,
        "trust_reason": _reasons(it),
        "trust_notes": list(it.trust_notes),
        "published": _published(it),
        "versions": getattr(it, "versions", {}) or {},
        "flags": list(getattr(it, "flags", []) or []),
        "snippet": it.text[:400],
    }


def _capped(it) -> bool:
    return any("capped" in n for n in it.trust_notes)


# What the question asks FOR, as opposed to what it names. A question can name five products and still
# be answered by a set of pages that never share a vocabulary with it; the ask is the part that has to be
# met, and a set of pages that covers every noun but never takes up the ask is not an answer.
COMPARE = re.compile(r"\b(vs\.?|versus|better|worse|best|compare[sd]?|comparison|which (one )?should|"
                     r"worth it|alternatives?|trade-?offs?)\b", re.I)
COMPARE_WORDS = re.compile(r"\b(vs\.?|versus|compared?|comparison|better|worse|best|alternative|"
                           r"trade-?offs?|pros|cons|choose)\b", re.I)
INTENT = (
    ("performance", re.compile(r"\b(faster|fastest|speed|speeds|slow|slower|slowest|performance|lag|optimi[sz]\w*)\b", re.I),
     re.compile(r"\b(faster|fast|speed|performance|optimi[sz]\w*|profil\w*|latency|benchmark)\b", re.I)),
    # "small side project" is not a request to shrink anything, so a bare "small" or "size" is not the
    # trigger: it has to be about a thing getting smaller.
    ("size", re.compile(r"\b(smaller|reduce\b.*\bsize|image size|bundle size|bloat\w*|too (big|large)|huge)\b", re.I),
     re.compile(r"\b(size|smaller|reduce|slim|bloat\w*|lightweight)\b", re.I)),
    ("cost", re.compile(r"\b(cheaper|cheapest|cost|costs|expensive|price|pricing|bill|billing)\b", re.I),
     re.compile(r"\b(cost|costs|cheaper|price|pricing|expensive|free|bill|billing)\b", re.I)),
    ("security", re.compile(r"\b(safer|safe|secure|security|vulnerab\w*|exploit\w*)\b", re.I),
     re.compile(r"\b(secur\w*|vulnerab\w*|cve|exploit\w*|safe|sanitiz\w*)\b", re.I)),
    ("reliability", re.compile(r"\b(reliable|reliability|flaky|stable|stability|robust\w*)\b", re.I),
     re.compile(r"\b(reliab\w*|flaky|stabil\w*|robust\w*|retry|retries|idempoten\w*)\b", re.I)),
    ("refactor", re.compile(r"\b(cleaner|simpler|readable|maintainable|maintainability|refactor\w*|messy)\b", re.I),
     re.compile(r"\b(refactor\w*|simpler|cleaner|maintainab\w*|readab\w*|rewrite|restructur\w*)\b", re.I)),
)


# "Should I rewrite my side project in Rust" is a decision about the asker's situation. A page answers it
# only by arguing about that decision - lessons, trade-offs, whether it is worth it - not by being a page
# about Rust rewrites. Without this category such a question passes on nouns alone.
ADVICE = re.compile(r"\b(should i|should we|is it worth|worth it|do i need|is it (a )?good idea|"
                    r"would you recommend)\b", re.I)
ADVICE_WORDS = re.compile(r"\b(should (i|you|we)|worth it|worth (the|doing)|recommend\w*|depends|"
                          r"trade-?offs?|pros and cons|lessons? learned|advice|consider\w*|whether to)\b", re.I)


def _takes_up(items: list, ask, label: str) -> list:
    """The items that take up the ask. A comparison or a recommendation has to be in the title to count:
    a page that happens to use the word "better" or "should" in a sentence is not comparing or advising."""
    if label in ("comparison", "advice"):
        return [i for i in items if ask.search(i.title or "")]
    return [i for i in items if ask.search(f"{i.title} {i.text}")]


def ask_of(question: str) -> tuple:
    """(label, pattern) for what the question asks for, or ("", None) when nothing can be named.

    Intent words come first: "the best way to make my python script faster" is a how-to, not a
    comparison, and the ask that has to be met is speed. Otherwise a comparison question's ask is the
    comparison itself, which is the piece a set of pages naming every product still has to contain."""
    for label, trigger, pattern in INTENT:
        if trigger.search(question):
            return label, pattern
    if ADVICE.search(question):
        return "advice", ADVICE_WORDS
    if COMPARE.search(question):
        return "comparison", COMPARE_WORDS
    return "", None


def set_level(items: list, question: str, floor: float = 0.45) -> dict | None:
    """Whether the shown results answer the question between them, when no single one does.

    The per-item gate is the right test for a question about one thing and the wrong test for a question
    that names five products: no document covers them all, every document is capped for covering part of
    the question, and the run says "not answerable" about evidence that, read together, does cover it.
    Measured 2026-12-16 on his own run: items covered 37-64% of the question each, and 85% between them.

    The gate that keeps junk out is the ask, not the coverage number. Pages that share every noun with
    the question and never take up what it asks for (a comparison, a speed-up, a price) do not pass,
    however well they cover the nouns - and a comparison has to be in a title, because a sentence that
    happens to use "better" is not a comparison. Coverage only stops a set that matches one word; the
    floor is 45% of the question's terms, and the reason always states the real figure so the calling
    model can weigh it. Measured on his own question: three comparison videos covering 45% of the terms,
    every one capped at 0.30, and the verdict was "not answerable".
    """
    if len(items) < 2:
        return None
    label, ask = ask_of(question)
    if ask is None:
        return None
    from . import trust as _trust
    from .trust import keywords as _keywords
    from .query import terms as _terms
    qterms = _terms(_keywords(question))
    if not qterms:
        return None
    coverage, _in_title, matched = _trust._coverage(
        qterms, " ".join(i.title or "" for i in items), " ".join(_trust._strip_boilerplate(i.text) for i in items))
    if coverage < floor:
        return None
    asked = _takes_up(items, ask, label)
    if not asked:
        return None
    sources = sorted({i.source for i in items})
    return {
        "answerable": True, "confidence": "moderate",
        "reason": (f"no single result covers the question, but {len(items)} results together cover "
                   f"{coverage:.0%} of it and {len(asked)} of them take up the {label} it asks about "
                   f"(from {', '.join(sources)}); this answer is assembled from parts, not found on one page"),
        "best_id": asked[0].id, "evidence_count": len(items), "citeable": len(asked),
        "sources": sources, "assembled": True,
        "assembled_from": [i.id for i in items],
    }


def verdict(items: list, errors: dict | None = None, skipped: dict | None = None, question: str = "",
            gaps: dict | None = None, tried: list | None = None) -> dict:
    """Whether the evidence answers the question, and why. Heuristic, and says so.

    The three outcomes a caller has to be able to tell apart:
      - nothing came back (unread sources, no matches): answerable False, confidence "none";
      - things came back but none of them covers the question: answerable False, "low";
      - at least one result is actually about the question: answerable True.
    """
    errors, skipped, gaps = errors or {}, skipped or {}, gaps or {}
    # Two different facts, said in two different clauses: a source that was not read, and a route that
    # answered but cannot see part of the question (an archive returns posts, not their comment threads;
    # web search returns a title, not the votes). Mixing them into one list made a gap read like a source.
    unread = sorted(set(errors) | set(skipped))
    gap_note = "; ".join(g for _, g in sorted(gaps.items()) if g)

    def _tail(reason: str) -> str:
        if unread:
            reason += f". Not checked: {', '.join(unread)}"
        if gap_note:
            reason += f". The route that served could not give: {gap_note}"
        return reason
    if not items:
        # One line, each source named once with what actually happened to it. The old text listed the
        # same sources twice under different headings ("returned nothing: github, reddit" and then the
        # renderer's "not checked: github, reddit"), which reads like a bug rather than a report.
        why = "no source returned a result"
        # Every source the run actually asked, so a source that came back empty is named too - it has no
        # error and no skip reason, and leaving it out made the line read as if it was never tried.
        said = []
        for s in sorted(set(errors) | set(skipped) | set(tried or [])):
            if s in errors:
                said.append(f"{s} could not be read")
            elif s in skipped:
                said.append(f"{s} returned nothing usable")
            else:
                said.append(f"{s} returned nothing")
        if said:
            why += ": " + ", ".join(said)
        # The per-source detail stays in `could_not_read` and `skipped`, and the terminal view prints it
        # under "No results from". A verdict line that repeats every reason is a paragraph, not a verdict.
        return {"answerable": False, "confidence": "none", "reason": why, "best_id": "",
                "evidence_count": 0, "citeable": 0, "sources": [], "unread": unread}

    citeable = [i for i in items if i.trust >= CITE_FLOOR and not _capped(i)]
    sources = sorted({i.source for i in citeable}) or sorted({i.source for i in items})
    # Only an intent or advice ask can refuse on its own. A comparison question's evidence is legitimately
    # one side per page - "rust vs go" is answered by a page about Rust and a page about Go - so the
    # comparison is judged by the set-level path instead, where a title that actually compares them counts.
    label, ask = ask_of(question) if question else ("", None)
    if label and label != "comparison" and ask is not None and not _takes_up(items, ask, label):
        why = (f"{len(items)} results came back and not one of them takes up the {label} the question asks "
               f"about, whatever they share with its words; they are context, not an answer")
        why = _tail(why)
        return {"answerable": False, "confidence": "low", "reason": why, "best_id": items[0].id,
                "evidence_count": len(items), "citeable": 0, "sources": sorted({i.source for i in items}),
                "unread": unread}
    if not citeable:
        assembled = set_level(items, question) if question else None
        if assembled:
            assembled["reason"] = _tail(assembled["reason"])
            assembled["unread"] = unread
            return assembled
        why = (f"{len(items)} results came back and none of them covers the question's "
               "terms well enough to cite; they are context, not an answer")
        why = _tail(why)
        return {"answerable": False, "confidence": "low",
                "reason": why,
                "best_id": items[0].id, "evidence_count": len(items), "citeable": 0,
                "sources": sources, "unread": unread}

    confidence = "high" if (len(citeable) >= 2 and len(sources) >= 2) else "moderate"
    reason = (f"{len(citeable)} of {len(items)} results cover the question "
              f"(from {', '.join(sources)})")
    if confidence == "moderate":
        reason += "; one source type only, so treat agreement as weak" if len(sources) < 2 else \
                  "; a single result carries it"
    reason = _tail(reason)
    return {"answerable": True, "confidence": confidence, "reason": reason,
            "best_id": citeable[0].id, "evidence_count": len(items), "citeable": len(citeable),
            "sources": sources, "unread": unread}


HOW_TO_ANSWER = (
    "Answer from the evidence below and nothing else. Write 2-5 sentences; put the id of the item "
    "behind each claim right after it, like [E2], and link its url the first time. If verdict.answerable "
    "is false, say the sources do not answer the question, name what is missing (an unread source, a "
    "version nobody covers, no match at all), and stop there: do not fill the gap from memory. "
    "If disagreements is non-empty, give both sides with their ids instead of choosing one."
)
