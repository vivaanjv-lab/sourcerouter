from __future__ import annotations
import re
from ..http import client
from ..models import Item, ReaderResult
import math

from ..query import note, present, relaxations, terms


def _clean(s):
    return re.sub(r"<[^>]+>", " ", s or "").replace("&#x27;", "'").replace("&quot;", '"').replace("&amp;", "&")


def _stories(c, qq, limit):
    """Ask for more than we will keep: Algolia orders by its own relevance and popularity, which
    puts the product's launch post first whether or not it is about the problem asked."""
    r = c.get("https://hn.algolia.com/api/v1/search",
              params={"query": qq, "tags": "story", "hitsPerPage": max(limit * 4, 20)})
    r.raise_for_status()
    return r.json().get("hits", [])


def _rank(hits, qt, limit):
    """Keep the threads whose title names the question, not just the product in it. Terms are
    weighted by how rare they are among the candidates: "Docker" or "sandbox" appearing in one title
    says more than "Playwright" appearing in three. Ties go to the discussion."""
    if not qt:
        return hits[:limit]
    titles = [(h.get("title") or "") for h in hits]
    n = len(titles)

    def weight(t):
        df = sum(1 for ti in titles if present(ti, t))
        return math.log((n + 1) / (df + 1)) + 1.0

    w = {t: weight(t) for t in qt}

    def score(h):
        ti = h.get("title") or ""
        return sum(w[t] for t in qt if present(ti, t))

    return sorted(hits, key=lambda h: (-score(h), -(h.get("points") or 0)))[:limit]


def read(query: str, limit: int = 8) -> ReaderResult:
    tries = relaxations(query)
    qq = tries[0]
    try:
        with client() as c:
            hits, used = [], qq
            for candidate in tries:
                hits = _stories(c, candidate, limit)
                used = candidate
                if hits:
                    break
            hits = _rank(hits, terms(query), limit)
            items = []
            for h in hits:
                oid = h["objectID"]
                items.append(Item("hn", h.get("title") or "", f"https://news.ycombinator.com/item?id={oid}",
                                  text=_clean(h.get("story_text") or ""), author=h.get("author", ""),
                                  created_ts=h.get("created_at_i"), score=h.get("points") or 0,
                                  comments=h.get("num_comments") or 0, extra={"external": h.get("url")}))
            # top comments of the best-discussed story hold the real opinions
            best = sorted(items, key=lambda i: -i.comments)[:1]
            for b in best:
                oid = b.url.split("=")[-1]
                cr = c.get("https://hn.algolia.com/api/v1/search", params={"tags": f"comment,story_{oid}", "hitsPerPage": 4})
                if cr.status_code == 200:
                    for h in cr.json().get("hits", []):
                        items.append(Item("hn", "Comment on: " + b.title, f"https://news.ycombinator.com/item?id={h['objectID']}",
                                          text=_clean(h.get("comment_text")), author=h.get("author", ""),
                                          created_ts=h.get("created_at_i"), score=h.get("points") or 0))
            if not items:
                return ReaderResult("hn", [], skipped="no Hacker News stories matched: " + note(query, used))
            res = ReaderResult("hn", items)
            if used != tries[0]:
                res.note = (f"Hacker News answered only the shortened query {used!r}; these are the "
                            f"closest threads on that, not necessarily on the whole question")
            return res
    except Exception as e:
        return ReaderResult("hn", [], error=f"couldn't read Hacker News ({qq!r}): {type(e).__name__}: {e}")
