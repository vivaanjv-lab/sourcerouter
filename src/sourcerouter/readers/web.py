"""Web search. Uses Tavily when TAVILY_API_KEY is set (1,000 free credits/month),
otherwise DuckDuckGo's HTML endpoint (no key, best effort)."""
from __future__ import annotations
import os, re, html
from urllib.parse import urlparse, parse_qs, unquote
from ..http import client
from ..models import Item, ReaderResult
from ..query import build, keep_relevant, note


def _ddg(query, limit):
    with client({"Accept": "text/html"}) as c:
        r = c.post("https://html.duckduckgo.com/html/", data={"q": query})
        if r.status_code == 202:  # soft rate limit: retry once after a pause
            import time; time.sleep(2)
            r = c.post("https://html.duckduckgo.com/html/", data={"q": query})
        r.raise_for_status()
        page = r.text
    items = []
    for m in re.finditer(r'<a rel="nofollow" class="result__a" href="([^"]+)">(.*?)</a>.*?class="result__snippet"[^>]*>(.*?)</a>', page, re.S):
        href, title, snip = m.groups()
        q = parse_qs(urlparse(href).query)
        url = unquote(q["uddg"][0]) if "uddg" in q else href
        clean = lambda s: html.unescape(re.sub(r"<[^>]+>", "", s)).strip()
        items.append(Item("web", clean(title), url, text=clean(snip)))
        if len(items) >= limit:
            break
    if not items:
        raise RuntimeError("no parsable results (DuckDuckGo may have challenged the request)")
    return items


def _bing_url(href: str) -> str:
    import base64
    q = parse_qs(urlparse(html.unescape(href)).query)
    u = (q.get("u") or [""])[0]
    if u.startswith("a1"):
        b = u[2:]
        try:
            return base64.urlsafe_b64decode(b + "=" * (-len(b) % 4)).decode()
        except Exception:
            return ""
    return html.unescape(href) if href.startswith("http") and "bing.com" not in href else ""


def _bing(query, limit):
    with client({"Accept": "text/html", "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/124 Safari/537.36"}) as c:
        r = c.get("https://www.bing.com/search", params={"q": query, "setlang": "en"})
        r.raise_for_status()
    items = []
    for blk in re.split(r'<li class="b_algo"', r.text)[1:]:
        m = re.search(r'<h2[^>]*><a[^>]*href="([^"]+)"[^>]*>(.*?)</a>', blk, re.S)
        if not m:
            continue
        url = _bing_url(m.group(1))
        if not url:
            continue
        sn = re.search(r'<p[^>]*>(.*?)</p>', blk, re.S)
        clean = lambda x: html.unescape(re.sub(r"<[^>]+>", "", x)).strip()
        items.append(Item("web", clean(m.group(2)), url, text=clean(sn.group(1)) if sn else ""))
        if len(items) >= limit:
            break
    if not items:
        raise RuntimeError("no parsable Bing results")
    return items


def _search(qq: str, limit: int):
    """DuckDuckGo, then Bing, on one query string."""
    try:
        return _ddg(qq, limit)
    except Exception as first:
        try:
            return _bing(qq, limit)
        except Exception as second:
            raise RuntimeError(f"DuckDuckGo: {first}; Bing: {second}")


def _host(url: str) -> str:
    import re as _re
    return _re.sub(r"^https?://(www\.)?", "", (url or "").lower()).split("/")[0]


def _owned_elsewhere(url: str) -> bool:
    """A site this tool already reads with its own reader, so the web reader adds nothing by returning it."""
    host = _host(url)
    return host.endswith("stackoverflow.com") or host.endswith("reddit.com") or host == "news.ycombinator.com"


def read(query: str, limit: int = 8) -> ReaderResult:
    qq = build(query)
    key = os.environ.get("TAVILY_API_KEY")
    try:
        if key:
            with client() as c:
                r = c.post("https://api.tavily.com/search", json={"api_key": key, "query": qq, "max_results": limit})
                r.raise_for_status()
                items = [Item("web", h["title"], h["url"], text=h.get("content", ""), score=0) for h in r.json().get("results", [])]
            if not items:
                return ReaderResult("web", [], skipped="no web results matched: " + note(query, qq))
            return ReaderResult("web", items)
        widened = ""
        try:
            items = _search(qq, limit)
        except Exception as first:
            # Before giving up on the web, ask the same index a shorter question: a long ANDed query is
            # the most common reason a search engine returns nothing, and the shortest version is the
            # subject of the question without its modifiers.
            short = " ".join(qq.split()[:3]) if len(qq.split()) > 3 else ""
            if not short:
                raise
            try:
                items = _search(short, limit)
                widened = f"; the full query returned nothing, so this is the shorter query {short!r}"
            except Exception:
                raise first
        raw = len(items)
        items = keep_relevant(items, qq.split()[0] if widened else qq)
        if not items:
            return ReaderResult("web", [], skipped="no web results matched: " + note(query, qq)
                                + (f" ({raw} came back, none mentioned the query)" if raw else ""))
        # The web reader exists to reach the pages no other reader can: the project's own docs, its
        # migration guide, the write-up. Measured 2026-12-16: the search index kept answering with
        # stackoverflow.com pages, which the Stack Overflow reader already read, so "web" was an echo
        # and the docs gap stayed open. When every result is a site another reader owns, ask once more
        # without it, and say which way the answer came.
        if not widened and items and all(_owned_elsewhere(it.url) for it in items):
            without = f"{qq} -site:stackoverflow.com -site:reddit.com"
            try:
                alt = keep_relevant(_search(without, limit), qq.split()[0])
            except Exception:
                alt = []
            if alt and not all(_owned_elsewhere(it.url) for it in alt):
                return ReaderResult("web", alt, note=f"web search, asked again without the sites that have "
                                                    f"their own reader ({', '.join(sorted({_host(i.url) for i in items}))} "
                                                    f"answered the first time)")
        res = ReaderResult("web", items)
        if widened:
            res.note = "web search" + widened
        return res
    except Exception as e:
        return ReaderResult("web", [], error=f"couldn't read web search ({qq!r}): {type(e).__name__}: {e}")
