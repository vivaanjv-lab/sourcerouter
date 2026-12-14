from __future__ import annotations
import os, calendar, time
from ..http import client
from ..query import build, keep_relevant, note
from ..models import Item, ReaderResult


def _ts(s):
    try:
        return calendar.timegm(time.strptime(s[:19], "%Y-%m-%dT%H:%M:%S"))
    except Exception:
        return None


MAXQ = 256      # documented GitHub search limit (characters)
MAXWORDS = 10   # GitHub ANDs every term: past a handful it matches repos that merely contain them
MAXPLAIN = 8    # plain terms kept before flags, versions and identifiers get their extra slots

SUFFIX_REPOS = " in:name,description,readme"   # measured 2026-12-15: without it, 0 results
SUFFIX_ISSUES = " is:issue"


def _q(query: str, suffix: str) -> str:
    """GitHub's share of the shared term selection (sourcerouter.query) plus its own hard limits."""
    return build(query, suffix, max_plain=MAXPLAIN, max_terms=MAXWORDS, max_chars=MAXQ)


def read(query: str, limit: int = 6) -> ReaderResult:
    headers = {"Accept": "application/vnd.github+json"}
    tok = os.environ.get("GITHUB_TOKEN")
    if tok:
        headers["Authorization"] = f"Bearer {tok}"
    items = []
    try:
        with client(headers) as c:
            r = c.get("https://api.github.com/search/repositories", params={"q": _q(query, SUFFIX_REPOS), "per_page": limit})
            r.raise_for_status()
            for h in r.json().get("items", []):
                items.append(Item("github", h["full_name"], h["html_url"], text=h.get("description") or "",
                                  author=h["owner"]["login"], created_ts=_ts(h["created_at"]),
                                  score=h["stargazers_count"], comments=h.get("open_issues_count", 0),
                                  extra={"kind": "repo", "stars": h["stargazers_count"], "pushed_ts": _ts(h["pushed_at"]),
                                         "archived": h.get("archived", False), "license": (h.get("license") or {}).get("spdx_id"),
                                         "language": h.get("language")}))
            ri = c.get("https://api.github.com/search/issues", params={"q": _q(query, SUFFIX_ISSUES), "sort": "best-match", "per_page": 4})
            if ri.status_code == 200:
                for h in ri.json().get("items", []):
                    items.append(Item("github", h["title"], h["html_url"], text=(h.get("body") or "")[:600],
                                      author=h["user"]["login"], created_ts=_ts(h["created_at"]),
                                      score=(h.get("reactions") or {}).get("total_count", 0), comments=h.get("comments", 0),
                                      extra={"kind": "issue", "state": h.get("state")}))
            elif ri.status_code in (403, 429):
                return ReaderResult("github", items, error="GitHub issue search rate-limited; set GITHUB_TOKEN for higher limits")
        items = keep_relevant(items, query)   # a repo whose name and description share nothing is not evidence
        if not items:
            return ReaderResult("github", [], skipped="no GitHub repositories or issues matched: "
                                + note(query, _q(query, SUFFIX_REPOS)))
        return ReaderResult("github", items)
    except Exception as e:
        return ReaderResult("github", items, error=f"couldn't read GitHub ({_q(query, SUFFIX_REPOS)!r}): {type(e).__name__}: {e}")
