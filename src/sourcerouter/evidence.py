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


def verdict(items: list, errors: dict | None = None, skipped: dict | None = None) -> dict:
    """Whether the evidence answers the question, and why. Heuristic, and says so.

    The three outcomes a caller has to be able to tell apart:
      - nothing came back (unread sources, no matches): answerable False, confidence "none";
      - things came back but none of them covers the question: answerable False, "low";
      - at least one result is actually about the question: answerable True.
    """
    errors, skipped = errors or {}, skipped or {}
    unread = sorted(set(errors) | set(skipped))
    if not items:
        why = "no source returned a result"
        if errors:
            why += f"; could not read: {', '.join(sorted(errors))}"
        if skipped:
            why += f"; returned nothing: {', '.join(sorted(skipped))}"
        return {"answerable": False, "confidence": "none", "reason": why, "best_id": "",
                "evidence_count": 0, "citeable": 0, "sources": [], "unread": unread}

    citeable = [i for i in items if i.trust >= CITE_FLOOR and not _capped(i)]
    sources = sorted({i.source for i in citeable}) or sorted({i.source for i in items})
    if not citeable:
        why = (f"{len(items)} results came back and none of them covers the question's "
               "terms well enough to cite; they are context, not an answer")
        if unread:
            why += f". Not checked: {', '.join(unread)}"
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
    if unread:
        reason += f". Not checked: {', '.join(unread)}"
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
