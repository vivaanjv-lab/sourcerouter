from __future__ import annotations
import re
from ..http import client
from ..models import Item, ReaderResult
from ..query import note, relaxations


def _search(c, qq, limit):
    r = c.get("https://api.stackexchange.com/2.3/search/advanced",
              params={"q": qq, "site": "stackoverflow", "order": "desc", "sort": "relevance",
                      "pagesize": limit, "filter": "withbody"})
    r.raise_for_status()
    return r.json().get("items", [])


def read(query: str, limit: int = 6) -> ReaderResult:
    tries = relaxations(query)
    qq = tries[0]
    try:
        with client() as c:
            raw, used = [], qq
            for candidate in tries:
                raw = _search(c, candidate, limit)
                used = candidate
                if raw:
                    break
            items = []
            for h in raw:
                body = re.sub(r"<[^>]+>", " ", h.get("body", ""))[:600]
                items.append(Item("stackoverflow", __import__("html").unescape(h["title"]), h["link"], text=body,
                                  author=(h.get("owner") or {}).get("display_name", ""), created_ts=h.get("creation_date"),
                                  score=h.get("score", 0), comments=h.get("answer_count", 0),
                                  extra={"accepted": bool(h.get("accepted_answer_id")), "tags": h.get("tags")}))
            if not items:
                return ReaderResult("stackoverflow", [], skipped="no Stack Overflow questions matched: "
                                    + note(query, used))
            return ReaderResult("stackoverflow", items)
    except Exception as e:
        return ReaderResult("stackoverflow", [], error=f"couldn't read Stack Overflow ({qq!r}): {type(e).__name__}: {e}")
