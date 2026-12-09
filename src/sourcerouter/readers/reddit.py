"""Reddit. With REDDIT_CLIENT_ID/SECRET: official OAuth API. Without keys (the default; Reddit
sometimes refuses new API apps): falls back to web search restricted to reddit.com threads
(`site:reddit.com/r`), so you get thread titles, links and search snippets, not full comment trees.
Old docstring: Reddit via official OAuth (free tier). Needs REDDIT_CLIENT_ID + REDDIT_CLIENT_SECRET
(script/app credentials from reddit.com/prefs/apps). Without them the reader is skipped
and the router says so, rather than scraping."""
from __future__ import annotations
import os, re
from ..http import client
from ..models import Item, ReaderResult


def read(query: str, limit: int = 8) -> ReaderResult:
    cid, sec = os.environ.get("REDDIT_CLIENT_ID"), os.environ.get("REDDIT_CLIENT_SECRET")
    if not (cid and sec):
        return _via_web(query, limit)
    try:
        with client() as c:
            tr = c.post("https://www.reddit.com/api/v1/access_token", auth=(cid, sec), data={"grant_type": "client_credentials"})
            tr.raise_for_status()
            tok = tr.json()["access_token"]
            r = c.get("https://oauth.reddit.com/search", headers={"Authorization": f"Bearer {tok}"},
                      params={"q": query, "sort": "relevance", "limit": limit, "type": "link"})
            r.raise_for_status()
            items = []
            for ch in r.json()["data"]["children"]:
                d = ch["data"]
                items.append(Item("reddit", d["title"], "https://www.reddit.com" + d["permalink"], text=d.get("selftext", ""),
                                  author=d.get("author", ""), created_ts=d.get("created_utc"), score=d.get("score", 0),
                                  comments=d.get("num_comments", 0), extra={"subreddit": d.get("subreddit")}))
            return ReaderResult("reddit", items)
    except Exception as e:
        return ReaderResult("reddit", [], error=f"couldn't read Reddit: {type(e).__name__}: {e}")


THREAD = re.compile(r"^https?://(www\.|old\.)?reddit\.com/r/[^/]+/comments/", re.I)


def _via_web(query: str, limit: int) -> ReaderResult:
    from . import web
    items, res = [], None
    for q in (f"site:reddit.com/r {query}", f"{query} reddit discussion", f"site:reddit.com {query}"):
        res = web.read(q, limit * 3)
        if res.error:
            continue
        for it in res.items:
            if THREAD.match(it.url) and it.url not in [i.url for i in items]:
                items.append(it)
        if len(items) >= 3:
            break
    if res is not None and res.error and not items:
        return ReaderResult("reddit", [], error="Reddit via web search failed: " + res.error)
    raw, items = items, []
    for it in raw:
        if not THREAD.match(it.url):
            continue
        sub = it.url.split("/r/")[1].split("/")[0]
        title = it.title.replace(" : " + sub, "").replace(" - Reddit", "").strip()
        items.append(Item("reddit", title, it.url.replace("old.reddit.com", "www.reddit.com"), text=it.text,
                          extra={"subreddit": sub, "via": "web-search snippet (no votes/comments available)"}))
        if len(items) >= limit:
            break
    return ReaderResult("reddit", items, skipped="" if items else "no Reddit threads found via web search")
