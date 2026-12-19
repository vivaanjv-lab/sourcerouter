"""Transparent trust scoring (0-1) and cross-check. Every point is explained."""
from __future__ import annotations
import math, re, time
from . import versions as _versions
from .models import Item
from .query import present as _has, rank as _term_rank, terms as _qterms

HYPE = re.compile(r"\b(game[- ]?changer|insane|you won'?t believe|10x|revolutionary|blow(s|n) your mind|secret|hack|guaranteed|link in bio|dm me|giveaway|sponsored|affiliate|promo code)\b", re.I)
EXPERIENCE = re.compile(r"\b(i (used|tried|ran|tested|switched|migrated)|we (used|tried|run)|in production|for \d+ (months|years|weeks)|my experience|worked for me|didn'?t work)\b", re.I)
EVIDENCE = re.compile(r"(https?://|```|benchmark|error:|traceback|\bv?\d+\.\d+\.\d+\b)", re.I)

BOILERPLATE = re.compile(
    r"\b(cookies?|subscribe to (our|the) newsletter|sign in|log in|all rights reserved|privacy policy|"
    r"terms of service|advertisement|accept all|enable javascript|javascript is disabled|"
    r"share this article|related articles|read more)\b", re.I)


def _strip_boilerplate(text: str) -> str:
    """Drop the sentences that are site furniture, not content.

    A page that says "we use cookies" and "subscribe to our newsletter" and mentions the question's
    product once in a nav bar is not about the question, but a term matcher counts that mention the same
    as a mention in the answer. This removes the sentences, so the coverage below is measured on what the
    page actually says."""
    parts = re.split(r"(?<=[.!?])\s+|\n+", text or "")
    return " ".join(p for p in parts if p and not BOILERPLATE.search(p))


def _coverage(qterms: list, title: str, text: str) -> tuple:
    """How much of the question a result actually covers: 0-1, with a term in the title counting
    fully, the same term only in the body counting 0.6, and rarer terms weighing more."""
    title, text = title.lower(), text.lower()
    total = got = 0.0
    in_title, matched = 0, []
    for t in qterms:
        w = 1.0 + min(1.0, _term_rank(t) / 3.0)
        total += w
        if _has(title, t):
            got += w; in_title += 1; matched.append(t)
        elif _has(text, t):
            got += 0.6 * w; matched.append(t)
    return (got / total if total else 0.0), in_title, matched


COVER_FLOOR = 0.5   # a result covering less than half the question cannot score above 0.30

STOP = set("the a an and or of to in is it for on with that this are be as at by from how do i you can what which should about vs".split())


def _words(s: str):
    def stem(w):
        for suf in ("ing", "es", "s", "ed"):
            if w.endswith(suf) and len(w) - len(suf) >= 3:
                return w[: -len(suf)]
        return w
    return {stem(w) for w in re.findall(r"[a-z0-9\+#\.]{3,}", s.lower()) if w not in STOP}


FILLER = set("out up into from get make way ways between best good better worth any is are does should would could can what which who why when where how do i you my me we it its the a an and or of to in for on with that this these those vs versus compare comparison library libraries tool tools recommend recommendation recommendations thoughts opinion use using there some".split())


FILLER_SET = FILLER


# Question scaffolding: words that carry no search signal in any phrasing.
SCAFFOLD = set("""latest recent recently news about than then into someone somebody anyone anybody
please thanks curious wonder difference differences happened""".split())

# Weak verbs and light verbs. Search APIs match these literally, so a sentence like
# "what happened with the Postgres 18 release" searched as-is returns nothing, while the same
# question reduced to "Postgres 18" returns real hits (measured on HN's API 2026-12-12).
WEAK = set("""happen release launch get got give gave give take took tell told say said know knew think
thought want wanted need needed look looking see saw seen find found try tried work works worked use
used using make made go went gone come came keep kept put run ran help allow let seem become mean
show showed show handle handles handled support supports feature features""".split())

SUFFIXES = ("ing", "ed", "es", "s", "d")


def _weak(w: str) -> bool:
    """True for scaffolding and weak verbs, in any inflection. Never for a token with a digit,
    so version numbers ("18", "3.12", "v2") always survive."""
    if any(ch.isdigit() for ch in w):
        return False
    lw = w.lower()
    if lw in SCAFFOLD or lw in WEAK:
        return True
    for suf in SUFFIXES:
        if lw.endswith(suf) and len(lw) - len(suf) >= 3 and lw[: -len(suf)] in WEAK:
            return True
    return False


def keywords(q: str) -> str:
    """Strip question filler, scaffolding and weak verbs so search APIs get terms, not sentences.
    Nouns, proper nouns and version numbers stay. Falls back to the original sentence if that
    would leave nothing, so a reader never gets an empty query."""
    tokens = re.findall(r"[A-Za-z0-9\+#\.\-]+", q)
    ws = [w for w in tokens if w.lower() not in FILLER and not _weak(w)]
    return " ".join(ws) or " ".join(tokens) or q


DOCS_URL = re.compile(r"^https?://docs\.|/docs?/|/documentation/|/reference/|/api/", re.I)


# How much a project's own documentation page gains, and how much of the question it must cover first.
# Named rather than inlined so the value can be swept against the frozen pools instead of guessed at.
DOCS_BOOST = 0.14
DOCS_COVERAGE = 0.4


def _is_docs_url(url: str) -> bool:
    """A page that is a project's own documentation rather than a thread about the project.

    Measured 2026-12-16: for the eslint, playwright-sandbox and kubernetes questions the documentation
    page that answers the question was in the pool and never shown, behind GitHub issues and Stack
    Overflow threads that mention the same words. An issue is one person's anecdote; the docs page is
    the answer. This is the signal that separates them, and it is the URL's own shape."""
    return bool(DOCS_URL.search(url or ""))


def score_item(it: Item, question: str, now: float | None = None) -> Item:
    now = now or time.time()
    s, notes = 0.35, []
    # popularity, log-scaled so viral posts do not dominate
    if it.score > 0:
        pts = min(0.2, 0.06 * math.log10(1 + it.score))
        s += pts; notes.append(f"+{pts:.2f} community score {it.score}")
    if it.comments >= 5:
        s += 0.06; notes.append(f"+0.06 discussion ({it.comments} comments)")
    # recency, but code/answers age gracefully
    if it.created_ts:
        age_days = max(0, (now - it.created_ts) / 86400)
        if age_days < 180:
            s += 0.08; notes.append("+0.08 recent (<6 months)")
        elif age_days > 365 * 3:
            s -= 0.08; notes.append("-0.08 old (>3 years), may be stale")
    # source-specific signals
    if it.source == "github":
        stars = it.extra.get("stars", it.score)
        if it.extra.get("kind") == "repo":
            if stars >= 500: s += 0.1; notes.append("+0.10 well-starred repo")
            pushed = it.extra.get("pushed_ts")
            if pushed and now - pushed > 365 * 86400:
                s -= 0.12; notes.append("-0.12 repo not updated in over a year")
            if it.extra.get("archived"):
                s -= 0.2; notes.append("-0.20 archived repo")
        if it.extra.get("state") == "closed" and it.extra.get("kind") == "issue":
            s += 0.05; notes.append("+0.05 closed issue (likely resolved)")
    if it.source == "stackoverflow" and it.extra.get("accepted"):
        s += 0.15; notes.append("+0.15 has accepted answer")
    # A question nobody answered is the question, not the answer. Measured 2026-12-16: the shown list for
    # "how to reduce Docker image size for Python apps" carried "Reducing docker image size: multistage
    # build or other suggestions" at rank 3 - a Stack Overflow question with no answers at all, which
    # outranked the accepted answer that does exist. The API reports the answer count, and the reader
    # stores it in `comments`; the web-search fallback has no such count, so it is exempt rather than
    # penalised for a number it does not have.
    if it.source == "stackoverflow" and "via" not in it.extra and it.comments == 0:
        s -= 0.25; notes.append("-0.25 no answers on this question yet: it asks the question, it does "
                                "not answer it")
    text = f"{it.title} {it.text}"
    if EXPERIENCE.search(text): s += 0.08; notes.append("+0.08 first-hand experience language")
    if EVIDENCE.search(text): s += 0.04; notes.append("+0.04 cites evidence (link/code/version)")
    if HYPE.search(text): s -= 0.15; notes.append("-0.15 promotional or hype language")
    if it.source == "social": s -= 0.05; notes.append("-0.05 social posts are unverified by default")
    # versions and dates: an answer about the wrong version, or one dated long before the question's
    # frame, is marked and moved, with the reason written down like every other point.
    vdelta, vnotes, vflags, vdetail = _versions.assess(it, question, now)
    if vdelta:
        s += vdelta
        notes.extend(vnotes)
    it.versions, it.flags = vdetail, vflags
    # relevance: measured against the terms the question kept, not against every word in it, and
    # weighted by how much each term identifies the subject, so a word every result happens to
    # contain ("python", "docker") cannot make a loose match look like an answer.
    qt = _qterms(keywords(question))   # the same terms the readers searched for
    coverage = 0.0
    if qt:
        clean = _strip_boilerplate(it.text)
        coverage, in_title, matched = _coverage(qt, it.title, clean)
        it.extra['overlap'] = round(coverage, 2)
        it.matched = list(matched)
        r = 0.30 * coverage - 0.15
        s += r
        in_body = len(matched) - in_title
        notes.append(f"{r:+.2f} relevance ({coverage:.0%} of the question's terms"
                     + (f", {in_title} in the title" if in_title else "")
                     + (f", {in_body} in the body" if in_body else "")
                     + (f": {', '.join(matched[:4])}" if matched else "") + ")")
    # the project's own documentation outranks a thread about the same problem, when it covers the question
    if coverage >= DOCS_COVERAGE and _is_docs_url(it.url):
        s += DOCS_BOOST
        notes.append(f"+{DOCS_BOOST:.2f} documentation page for the subject, not a thread about it")
    # comparison questions: reward items that mention both sides
    m = re.split(r"\s+(?:vs\.?|versus|or)\s+", re.sub(r"^(is|are|should i use|which is better[:,]?)\s+", "", question.lower()), maxsplit=1)
    if len(m) == 2 and re.search(r"\b(vs\.?|versus)\b", question.lower()):
        left, right = _words(m[0]) - FILLER_SET, _words(m[1]) - FILLER_SET
        tw = _words(text)
        if left & tw and right & tw:
            s += 0.1; notes.append("+0.10 mentions both sides of the comparison")
        else:
            s -= 0.06; notes.append("-0.06 only covers one side of the comparison")
    if it.source == "hn" and it.title.lower().startswith("show hn") and not re.search(r"\b(show hn)\b", question.lower()):
        s -= 0.08; notes.append("-0.08 Show HN is a self-promotion post, not independent evidence")
    # A result that covers little of the question is not an answer to it, whatever its popularity:
    # without this, a Show HN post that merely contains the question's words scored like a real
    # answer. The ceiling is stated in the notes so the number is never unexplained.
    if qt:
        ceiling = 0.20 if coverage == 0 else 0.30 if coverage < COVER_FLOOR else None
        if ceiling is not None and s > ceiling:
            notes.append(f"capped at {ceiling:.2f}: it covers {coverage:.0%} of the question's terms, "
                         f"so popularity and recency cannot make it evidence for this question")
            s = ceiling
    it.trust = max(0.0, min(1.0, round(s, 3)))
    it.trust_notes = notes
    return it


POS = re.compile(r"\b(great|love|recommend|works? (well|great|fine)|solid|reliable|fast|best|good|worth|stable|happy)\b", re.I)
NEG = re.compile(r"\b(avoid|broken|buggy|slow|terrible|waste|scam|doesn'?t work|didn'?t work|unreliable|regret|worse|bad|abandoned|deprecated|vulnerab\w+)\b", re.I)


def stance(it: Item) -> int:
    t = f"{it.title} {it.text}"
    p, n = len(POS.findall(t)), len(NEG.findall(t))
    return 1 if p > n else -1 if n > p else 0


def cross_check(items: list[Item]) -> dict:
    """Agreement across independent sources + explicit disagreements."""
    pos = [i for i in items if stance(i) > 0]
    neg = [i for i in items if stance(i) < 0]
    sources = {i.source for i in items}
    out = {"sources_used": sorted(sources), "positive": len(pos), "negative": len(neg),
           "disagreement": False, "notes": []}
    if len(pos) >= 2 and len(neg) >= 2 or (pos and neg and min(len(pos), len(neg)) >= 1 and max(len(pos), len(neg)) >= 3):
        out["disagreement"] = True
        out["notes"].append(
            f"Sources disagree: {len(pos)} lean positive, {len(neg)} lean negative. "
            "Showing both sides below.")
        out["for"] = [{"title": i.title, "url": i.url, "source": i.source, "trust": i.trust} for i in sorted(pos, key=lambda x: -x.trust)[:3]]
        out["against"] = [{"title": i.title, "url": i.url, "source": i.source, "trust": i.trust} for i in sorted(neg, key=lambda x: -x.trust)[:3]]
    if len(sources) < 2:
        out["notes"].append("Only one source type returned results; treat as weak evidence.")
    return out
