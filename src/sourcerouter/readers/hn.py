from __future__ import annotations
import re
from ..http import client
from ..models import Item, ReaderResult
from ..query import note, relaxations


def _clean(s):
    return re.sub(r"<[^>]+>", " ", s or "").replace("&#x27;", "'").replace("&quot;", '"').replace("&amp;", "&")


def _stories(c, qq, limit):
    r = c.get("https://hn.algolia.com/api/v1/search",
              params={"query": qq, "tags": "story", "hitsPerPage": limit})
    r.raise_for_status()
    return r.json().get("hits", [])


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
            return ReaderResult("hn", items)
    except Exception as e:
        return ReaderResult("hn", [], error=f"couldn't read Hacker News ({qq!r}): {type(e).__name__}: {e}")
