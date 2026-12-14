from __future__ import annotations
import os, calendar, time
from ..http import client
from ..models import Item, ReaderResult


def _ts(s):
    try:
        return calendar.timegm(time.strptime(s[:19], "%Y-%m-%dT%H:%M:%S"))
    except Exception:
        return None


MAXQ = 256     # documented GitHub search limit (characters)
MAXWORDS = 20  # measured 2026-12-14: unauthenticated search answered 422 "longer than 256 characters"
               # at ~28 terms / ~200 chars, well under 256, so cap terms too (see tests)


def _q(query: str, suffix: str) -> str:
    """Trim query to fit GitHub's search limits, keeping the earliest words."""
    budget = MAXQ - len(suffix)
    words, n = [], 0
    for w in query.split():
        if len(words) >= MAXWORDS or n + len(w) + 1 > budget:
            break
        words.append(w)
        n += len(w) + 1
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
