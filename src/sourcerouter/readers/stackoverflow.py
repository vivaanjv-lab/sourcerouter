from __future__ import annotations
import re
from ..http import client
from ..models import Item, ReaderResult


def read(query: str, limit: int = 6) -> ReaderResult:
    try:
        with client() as c:
            r = c.get("https://api.stackexchange.com/2.3/search/advanced",
                      params={"q": query, "site": "stackoverflow", "order": "desc", "sort": "relevance",
                              "pagesize": limit, "filter": "withbody"})
            r.raise_for_status()
            items = []
            for h in r.json().get("items", []):
                body = re.sub(r"<[^>]+>", " ", h.get("body", ""))[:600]
                items.append(Item("stackoverflow", re.sub("&#39;", "'", h["title"]).replace("&quot;", '"'), h["link"], text=body,
                                  author=(h.get("owner") or {}).get("display_name", ""), created_ts=h.get("creation_date"),
                                  score=h.get("score", 0), comments=h.get("answer_count", 0),
                                  extra={"accepted": bool(h.get("accepted_answer_id")), "tags": h.get("tags")}))
            return ReaderResult("stackoverflow", items)
    except Exception as e:
        return ReaderResult("stackoverflow", [], error=f"couldn't read Stack Overflow: {type(e).__name__}: {e}")
