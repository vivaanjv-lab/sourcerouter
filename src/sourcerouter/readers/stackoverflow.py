from __future__ import annotations
import re
from ..http import client
from ..models import Item, ReaderResult
from ..query import note, relaxations


def _search(c, qq, limit):
    r = c.get("https://api.stackexchange.com/2.3/search/advanced",
              params={"q": qq, "site": "stackoverflow", "order": "desc", "sort": "relevance",
                      "pagesize": limit, "filter": "withbody"})
    if r.status_code != 200:
        # Stack Exchange reports an exhausted quota as 400 with a throttle_violation body, not as 429,
        # so the status alone is not enough to tell "you are over the quota" from "your query is wrong".
        why = ""
        try:
            d = r.json()
            why = f"{d.get('error_name', '')} {d.get('error_message', '')}".strip()
        except Exception:
            why = r.text[:200]
        raise RuntimeError(f"stackexchange answered {r.status_code}: {why}")
    return r.json().get("items", [])


SO_LINK = re.compile(r"^https?://(www\.)?stackoverflow\.com/questions/\d+/", re.I)


def via_web(query: str, limit: int = 6, why: str = "") -> ReaderResult:
    """Thin Stack Overflow coverage when the API refuses.

    The API's anonymous quota is 300 requests a day per IP, which a few dozen research questions spend,
    and its own HTML search answers 403 to this project's machine (measured 2026-12-15). A web search
    restricted to stackoverflow.com still returns the questions with their titles and links, which is
    enough to cite and enough to read with read_source. Every item says it came that way."""
    from . import web
    res = web.read(f"site:stackoverflow.com {query}", limit * 3)
    if res.error:
        return ReaderResult("stackoverflow", [], error=f"{why}; web search fallback failed: {res.error}")
    items = []
    for it in res.items:
        if not SO_LINK.match(it.url):
            continue
        items.append(Item("stackoverflow", it.title, it.url, text=it.text,
                          extra={"via": "web search on stackoverflow.com (API quota exhausted; no votes or "
                                        "accepted-answer flag)"}))
        if len(items) >= limit:
            break
    if not items:
        return ReaderResult("stackoverflow", [], skipped=f"{why}; no Stack Overflow questions came back "
                                                        "from web search either")
    return ReaderResult("stackoverflow", items, note=f"{why}; titles and links from web search instead "
                                                    "(no votes, no accepted-answer flag)")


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
        why = f"couldn't read Stack Overflow ({qq!r}): {type(e).__name__}"
        msg = str(e).lower()
        if any(k in msg for k in ("throttle", "too many requests", "429", "quota")):
            return via_web(query, limit, why="Stack Overflow API quota exhausted")
        return ReaderResult("stackoverflow", [], error=f"{why}: {e}")
