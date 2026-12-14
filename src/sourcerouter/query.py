"""One term-selection strategy for every reader.

Every source here ANDs the terms it is handed: GitHub's search, HN's Algolia index, Stack Exchange's
advanced search, Reddit's JSON search. Send a natural-language question as it was asked and the query
matches nothing, and the reader comes back with zero items and no reason. Measured 2026-12-15 on the
three proof questions: HN and Stack Overflow returned zero for all three that way.

So the selection lives here, once, and every reader calls it: keep the question's own order (a
question names its subject early), drop the terms that match everything, and stop at a handful of
terms. Readers with a hard limit of their own pass it in (GitHub: 256 characters, and its search
starts matching unrelated repos past a handful of terms).
"""
from __future__ import annotations
import re

# Question scaffolding and filler that survives keyword extraction: instruction words ("include",
# "official"), filler ("actually", "people"), and the abbreviations that come with an error quote.
NOISE = set("""actually include includes including people common commonly like official guidance
docs documentation real-world realworld disagree inside things thing e.g i.e etc eg ie""".split())

# Words that match nearly every document in a code or discussion index, so they cost a slot and
# narrow nothing.
GENERIC = set("""error errors fail fails failed failing fix fixes fixing issue issues problem problems
running run runs install installing use using get got work works working help need want try trying
best good bad way ways faster fast fastest slower slow quick quickest new recent current latest
package packages benchmark benchmarks outdated version versions support supported update updates
no not without as at by for from into onto over under about after before during while where when
what which who why how does did doing done have has had was were been being""".split())

# Words about the research act rather than its subject: a question phrased as an instruction
# ("tell me where the sources disagree") leaks these into the query and they match nothing useful.
META = set("""claim claims source sources evidence report reports answer answers opinion opinions
debate argument tell me gap narrowed""".split())

# A version number, a flag, an identifier or a CVE: the terms most likely to be in a real hit.
IDENT = re.compile(r"[+#._/]|^-|\d")

MAX_PLAIN = 8   # terms kept before anything else has to compete
MAX_TERMS = 10  # hard ceiling, so a query never grows past what an ANDing index can match


def _is_year(core: str) -> bool:
    """Bare years and year ranges ("2026", "2025-2026") narrow a search to nothing."""
    return bool(re.fullmatch(r"(19|20)\d\d(-(19|20)\d\d)?", core))


def terms(query: str, max_plain: int = MAX_PLAIN, max_terms: int = MAX_TERMS) -> list[str]:
    """The terms worth searching for, in the order the question asked them."""
    seen, words = set(), []
    for w in query.split():
        core = w.strip(".,;:!?()[]{}<>\"'")
        low = core.lower()
        if (not core or low in seen or low in NOISE or low in GENERIC or low in META
                or _is_year(core)):
            continue
        seen.add(low)
        if len(words) < max_plain or (IDENT.search(core) and len(words) < max_terms):
            words.append(w)
    return words


def build(query: str, suffix: str = "", max_plain: int = MAX_PLAIN, max_terms: int = MAX_TERMS,
          max_chars: int | None = None) -> str:
    """The query string a reader should send."""
    words = terms(query, max_plain, max_terms)
    if not words:                                     # everything was noise: ask as asked
        words = query.split()[:max_plain]
    if max_chars is not None:
        budget = max_chars - len(suffix)
        while words and len(" ".join(words)) > budget:
            words.pop()
    return " ".join(words) + suffix


def rank(term: str) -> float:
    """How much a term narrows a search, for picking which ones to keep when the query has to get
    shorter. A capitalised word is usually a product or a proper noun, a flag or version is usually
    the thing the answer is about, and a longer word is usually more specific than a short one."""
    core = term.strip(".,;:!?()[]{}<>\"'")
    if not core:
        return 0.0
    s = 0.0
    if core[0].isupper():
        s += 2.0
    if IDENT.search(core):
        s += 1.5
    s += min(1.5, 0.25 * max(0, len(core) - 4))
    return s


def relaxations(query: str, max_plain: int = MAX_PLAIN, max_terms: int = MAX_TERMS,
                steps: tuple = (MAX_PLAIN, 5, 3, 2), limit: int = 5) -> list[str]:
    """Queries to try in order for an index that ANDs every term: the full selection, then the
    subject alone. Measured 2026-12-15: HN and Stack Overflow answered nothing for eight terms of a
    Playwright/Docker question and six hits for the two words "playwright sandbox". Returning empty
    because the query was too precise looks exactly like returning empty because there is nothing
    there, and the reader cannot tell the user which happened.

    The fallbacks keep the most identifying terms rather than the earliest ones, because a quoted
    error ("No usable sandbox") can arrive before the product it belongs to. The last candidates
    drop flags and punctuation: HN's index answers nothing at all for "--no-sandbox" while GitHub
    needs it, so the two cannot share one query."""
    full = terms(query, max_plain, max_terms) or query.split()[:max_plain]
    ranked = [full[i] for i in sorted(range(len(full)), key=lambda i: (-rank(full[i]), i))]
    plain = [w for w in ranked if re.fullmatch(r"[A-Za-z0-9]{2,}", w.strip(".,;:!?()[]{}<>\"'"))]
    out, seen = [], set()
    for pool, n in [(full, steps[0])] + [(ranked, n) for n in steps[1:]] + [(plain, 2), (plain, 3)]:
        candidate = " ".join(pool[:n])
        if candidate and candidate not in seen:
            seen.add(candidate); out.append(candidate)
        if len(out) >= limit:
            break
    return out


def note(original: str, built: str) -> str:
    """What a reader actually asked for, for the "came back empty" reason it hands back."""
    got, sent = len(built.split()), len(original.split())
    if got < sent:
        return f"asked {got} of {sent} terms: {built!r}"
    return f"asked {built!r}"


def present(text: str, term: str) -> bool:
    """Whether a term appears in the text. Word-boundary for plain words ("uv" must not match
    "uvular"), plain substring for flags and versions ("--no-sandbox", "3.12")."""
    t = term.lower()
    if re.fullmatch(r"[a-z0-9]+", t):
        return re.search(rf"\b{re.escape(t)}\b", text.lower()) is not None
    return t in text.lower()


def keep_relevant(items, query: str, min_terms: int = 1) -> list:
    """Drop results that share no word with what was asked.

    DuckDuckGo answers a challenged or throttled request with a generic page, and the HTML parser
    hands back its links as evidence: measured 2026-12-15, "usable sandbox Playwright Chromium
    Docker" came back as five Osaka Gas USA pages, and "uv pip Python" as five Microsoft pages.
    An item with nothing in common with the query is not evidence, and saying "no web results
    matched" is more honest than printing it."""
    plain = " ".join(w for w in query.split() if ":" not in w and "/" not in w)  # drop search operators
    words = {w.lower() for w in re.split(r"\W+", plain) if len(w) >= 3}
    if not words:
        return items
    out = []
    for it in items:
        hay = f"{it.title} {it.text}".lower()
        if sum(1 for w in words if w in hay) >= min_terms:
            out.append(it)
    return out
