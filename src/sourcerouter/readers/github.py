from __future__ import annotations
import os, re, calendar, time
from ..http import client
from ..models import Item, ReaderResult


def _ts(s):
    try:
        return calendar.timegm(time.strptime(s[:19], "%Y-%m-%dT%H:%M:%S"))
    except Exception:
        return None


MAXQ = 256      # documented GitHub search limit (characters)
MAXWORDS = 10   # GitHub ANDs every term. Past a handful of terms a query stops matching by topic
MAXPLAIN = 8    # and starts matching repos that happen to contain all the words: the 20-term cap
                # that fixed the 422 (2026-12-14) still returned BackstopJS forks and "For learning"
                # for a Playwright-in-Docker question (measured 2026-12-15).

# Question scaffolding and filler that survives keyword extraction: instruction words ("include",
# "official"), filler ("actually", "people"), and the abbreviations that come with an error quote.
NOISE = set("""actually include includes including people common commonly like official guidance
docs documentation real-world realworld disagree inside things thing e.g i.e etc eg ie""".split())

# Words that match nearly every repository, so they cost a slot and narrow nothing.
GENERIC = set("""error errors fail fails failed failing fix fixes fixing issue issues problem problems
running run runs install installing use using get got work works working help need want try trying
best good bad way ways faster fast fastest slower slow quick quickest new recent current latest
package packages benchmark benchmarks outdated version versions support supported update updates
no not without as at by for from into onto over under about after before during while where when
what which who why how does did doing done have has had was were been being""".split())

# Words about the research act rather than its subject: a question phrased as an instruction
# ("tell me where the sources disagree") leaks these into the query and they match nothing useful.
META = set("""claim claims source sources evidence report reports answer answers opinion opinions
debate argument tell me""".split())

# A version number, a flag, an identifier or a CVE: the terms most likely to be the answer's key.
IDENT = re.compile(r"[+#._/]|^-|\d")   # c++, node.js, sqlite-vec, --no-sandbox, 3.12, CVE-2025-48757


def _is_year(core: str) -> bool:
    """Bare years and year ranges ("2026", "2025-2026") narrow a repository search to nothing."""
    return bool(re.fullmatch(r"(19|20)\d\d(-(19|20)\d\d)?", core))


def _q(query: str, suffix: str) -> str:
    """Fit a query to GitHub's search limits by keeping the terms that name the topic, in the order
    the question asked them. Position is a decent proxy for importance in a real question ("Is uv
    faster than pip", "Playwright ... Docker sandbox"), so the head of the question is kept and the
    tail, where the "Include ... and docs" instruction padding lives, is what gets cut. Terms that
    look like a version, a flag or an identifier (--no-sandbox, c++, 3.12) are kept past the plain
    limit because they are what a real hit is likely to contain."""
    budget = MAXQ - len(suffix)
    seen, words = set(), []
    for w in query.split():
        core = w.strip(".,;:!?()[]{}<>\"'")
        low = core.lower()
        if (not core or low in seen or low in NOISE or low in GENERIC or low in META
                or _is_year(core)):
            continue
        seen.add(low)
        if len(words) < MAXPLAIN or (IDENT.search(core) and len(words) < MAXWORDS):
            words.append(w)
    if not words:                                    # everything was noise: keep the question as asked
        words = query.split()[:MAXPLAIN]
    while words and len(" ".join(words)) > budget:   # still too long: drop from the tail
        words.pop()
    return " ".join(words) + suffix


def read(query: str, limit: int = 6) -> ReaderResult:
    headers = {"Accept": "application/vnd.github+json"}
    tok = os.environ.get("GITHUB_TOKEN")
    if tok:
        headers["Authorization"] = f"Bearer {tok}"
    items = []
    try:
        with client(headers) as c:
            r = c.get("https://api.github.com/search/repositories", params={"q": _q(query, " in:name,description,readme"), "per_page": limit})
            r.raise_for_status()
            for h in r.json().get("items", []):
                items.append(Item("github", h["full_name"], h["html_url"], text=h.get("description") or "",
                                  author=h["owner"]["login"], created_ts=_ts(h["created_at"]),
                                  score=h["stargazers_count"], comments=h.get("open_issues_count", 0),
                                  extra={"kind": "repo", "stars": h["stargazers_count"], "pushed_ts": _ts(h["pushed_at"]),
                                         "archived": h.get("archived", False), "license": (h.get("license") or {}).get("spdx_id"),
                                         "language": h.get("language")}))
            ri = c.get("https://api.github.com/search/issues", params={"q": _q(query, " is:issue"), "sort": "best-match", "per_page": 4})
            if ri.status_code == 200:
                for h in ri.json().get("items", []):
                    items.append(Item("github", h["title"], h["html_url"], text=(h.get("body") or "")[:600],
                                      author=h["user"]["login"], created_ts=_ts(h["created_at"]),
                                      score=(h.get("reactions") or {}).get("total_count", 0), comments=h.get("comments", 0),
                                      extra={"kind": "issue", "state": h.get("state")}))
            elif ri.status_code in (403, 429):
                return ReaderResult("github", items, error="GitHub issue search rate-limited; set GITHUB_TOKEN for higher limits")
        return ReaderResult("github", items)
    except Exception as e:
        return ReaderResult("github", items, error=f"couldn't read GitHub: {type(e).__name__}: {e}")
