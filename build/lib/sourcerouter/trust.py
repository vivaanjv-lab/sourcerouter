"""Transparent trust scoring (0-1) and cross-check. Every point is explained."""
from __future__ import annotations
import math, re, time
from .models import Item

HYPE = re.compile(r"\b(game[- ]?changer|insane|you won'?t believe|10x|revolutionary|blow(s|n) your mind|secret|hack|guaranteed|link in bio|dm me|giveaway|sponsored|affiliate|promo code)\b", re.I)
EXPERIENCE = re.compile(r"\b(i (used|tried|ran|tested|switched|migrated)|we (used|tried|run)|in production|for \d+ (months|years|weeks)|my experience|worked for me|didn'?t work)\b", re.I)
EVIDENCE = re.compile(r"(https?://|```|benchmark|error:|traceback|\bv?\d+\.\d+\.\d+\b)", re.I)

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


def keywords(q: str) -> str:
    """Strip question filler so search APIs get terms, not sentences."""
    ws = [w for w in re.findall(r"[A-Za-z0-9\+#\.\-]+", q) if w.lower() not in FILLER]
    return " ".join(ws) or q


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
    text = f"{it.title} {it.text}"
    if EXPERIENCE.search(text): s += 0.08; notes.append("+0.08 first-hand experience language")
    if EVIDENCE.search(text): s += 0.04; notes.append("+0.04 cites evidence (link/code/version)")
    if HYPE.search(text): s -= 0.15; notes.append("-0.15 promotional or hype language")
    if it.source == "social": s -= 0.05; notes.append("-0.05 social posts are unverified by default")
    # relevance
    qw = _words(question)
    if qw:
        tw, bw = _words(it.title), _words(it.text)
        overlap = (len(qw & tw) * 1.0 + len((qw & bw) - tw) * 0.6) / len(qw)
        overlap = min(1.0, overlap)
        r = 0.3 * overlap - 0.15
        it.extra['overlap'] = round(overlap, 2)
        s += r; notes.append(f"{r:+.2f} relevance (matches {overlap:.0%} of question terms)")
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
