"""Rule-based question classifier + source router. No LLM needed."""
from __future__ import annotations
import re

QTYPES = {
    "code": r"\b(how (do|to|can)|implement|library|package|repo|github|sdk|api|install|error|exception|bug|stack ?trace|snippet|example code|open[- ]source|framework|tool for)\b",
    "opinion": r"\b(worth it|any good|is it good|recommend|opinion|experience|review|thoughts|should i|better|best|vs\.?|versus|compare|comparison|alternatives?|pros and cons|legit|scam|faster than|slower than|cheaper than|which (one )?should)\b",
    "news": r"\b(news|announce|announced|released?|launch(ed)?|latest|new|today|this week|update|rumou?r|breaking|funding|raised)\b",
    "research": r"\b(paper|study|research|benchmark|survey|arxiv|evaluation|state of the art|sota)\b",
    "troubleshoot": r"\b(not working|fails?|failing|crash\w*|can'?t|cannot|won'?t|issue|problem|fix|broken|timeout|denied|refused|permission|errno|segfault|exception|not using|isn'?t using|not being used|ignored|not picked up|no effect|hangs?)\b",
}

# per question type: ordered list of (source, why)
ROUTES = {
    "code": [("github", "working code, issues and releases are the primary evidence"),
             ("stackoverflow", "accepted answers show what actually works"),
             ("web", "the project's own documentation and migration guide live on the web, and no other reader reaches them"),
             ("hn", "builders discuss tradeoffs and alternatives"),
             ("youtube", "walkthroughs show the thing being done end to end")],
    "troubleshoot": [("github", "open/closed issues often hold the exact fix"),
                     ("stackoverflow", "accepted answers for the same error"),
                     ("web", "the project's own troubleshooting page and its migration notes"),
                     ("reddit", "people who hit the same problem report workarounds"),
                     ("youtube", "someone demonstrating the same failure and the fix")],
    "opinion": [("reddit", "real usage experience and disagreement"),
                ("hn", "technical users argue with specifics"),
                ("youtube", "hands-on comparisons with the product in frame"),
                ("web", "reviews and write-ups for context"),
                ("social", "builders post first on X/LinkedIn (opt-in, logged in)")],
    "news": [("hn", "fast, upvoted news with discussion"),
             ("web", "primary announcements"),
             ("social", "builders post first on X/LinkedIn (opt-in, logged in)")],
    "research": [("web", "papers and primary sources"),
                 ("hn", "expert critique of the claims"),
                 ("github", "reference implementations")],
    "general": [("web", "broad coverage"), ("reddit", "experience"), ("hn", "technical discussion")],
}


def classify(question: str) -> str:
    q = question.lower()
    scores = {t: len(re.findall(p, q)) for t, p in QTYPES.items()}
    # troubleshoot beats code when an error is described
    best = max(scores, key=lambda t: scores[t])
    if scores[best] == 0:
        return "general"
    return best


def route(question: str, memory_boost: dict | None = None, max_sources: int = 3):
    """Return (qtype, [(source, why)]). memory_boost: {source: weight} learned from past runs.

    An opinion question gets four sources rather than three, because the two kinds of evidence it needs
    live in different places: YouTube answers "which is better" with someone using the tools, and the
    written comparison that says why is on the web. Measured 2026-12-16 on the relevance instrument:
    with web in the plan and YouTube fourth, the opinion questions' answer pages were found; with
    YouTube in the plan and web fourth, four of them lost the page that answered them (the uv vs pip
    docs, the Rust vs Go comparison, the SQLite vs Postgres write-up). Both, at the cost of one more
    reader running in parallel.
    """
    qtype = classify(question)
    base = list(ROUTES[qtype])
    if memory_boost:
        n = len(base)
        ranked = sorted(enumerate(base), key=lambda p: -(n - p[0]) - 6.0 * memory_boost.get(p[1][0], 0.0))
        base = [b for _, b in ranked]
    if qtype in ("opinion", "code", "troubleshoot") and max_sources == 3:
        max_sources = 4
    return qtype, base[:max_sources]
