"""Monid: an OPTIONAL hosted fallback for Reddit and YouTube reads. OFF by default.

Why it exists: Reddit refuses this kind of network outright (its own JSON answers 403), so a
hosted reader is the only way to get vote counts and comment text without an account. Monid's
free tier covers Reddit search, Reddit comments, YouTube search, video details and transcripts.

Rules this file enforces:
- off unless SOURCEROUTER_MONID=1 AND MONID_API_KEY is set; it is never the default path for
  Reddit or YouTube, only a fallback after the local readers came back empty
- free endpoints only (`sft` provider, `/free/...` paths, maxCost 0), so a run can never be
  charged. A paid endpoint id is refused before the request goes out.
- a local daily cap (SOURCEROUTER_MONID_DAILY_CAP, default 50) under their 300/day, counted in
  ~/.sourcerouter/monid_calls.json, so a loop in our code cannot burn the whole allowance.

Request shape from their docs (2026-12-11): POST https://api.monid.ai/v1/run with a Bearer key and
{"provider","endpoint","maxCost","input":{"body","queryParams","pathParams"}}. The free endpoints
were listed from their public registry (provider `sft`). The exact response body of a free social
run is not verified here because no key was available; parse_items() therefore reads the payload
by shape instead of by fixed field names.
"""
from __future__ import annotations
import json, os, pathlib, time
from ..http import client
from ..models import Item, ReaderResult

BASE = os.environ.get("SOURCEROUTER_MONID_BASE") or "https://api.monid.ai"
PROVIDER = "sft"
FREE = {
    "reddit": "/free/reddit/search",
    "reddit_comments": "/free/reddit/comments",
    "reddit_post": "/free/reddit/post",
    "youtube": "/free/youtube/search",
    "youtube_video": "/free/youtube/video",
    "youtube_transcript": "/free/youtube/transcript",
}
def counter_path() -> pathlib.Path:
    return pathlib.Path(os.environ.get("SOURCEROUTER_MONID_COUNTER")
                        or (pathlib.Path.home() / ".sourcerouter" / "monid_calls.json"))


def enabled() -> bool:
    return (os.environ.get("SOURCEROUTER_MONID", "").strip().lower() in ("1", "true", "yes")
            and bool(os.environ.get("MONID_API_KEY")))


def why_disabled() -> str:
    if os.environ.get("SOURCEROUTER_MONID", "").strip().lower() not in ("1", "true", "yes"):
        return "off (set SOURCEROUTER_MONID=1 to allow the hosted fallback)"
    if not os.environ.get("MONID_API_KEY"):
        return "off (SOURCEROUTER_MONID is on but MONID_API_KEY is not set)"
    return "on"


def daily_cap() -> int:
    try:
        return max(0, int(os.environ.get("SOURCEROUTER_MONID_DAILY_CAP", "50")))
    except ValueError:
        return 50


def _today() -> str:
    return time.strftime("%Y-%m-%d", time.gmtime())


def calls_today() -> int:
    try:
        d = json.loads(counter_path().read_text())
        return int(d.get(_today(), 0))
    except Exception:
        return 0


def _bump():
    d = {_today(): calls_today() + 1}  # keep one day only, nothing to prune later
    try:
        path = counter_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(d))
    except Exception:
        pass


def run(endpoint: str, query_params: dict | None = None, body: dict | None = None) -> tuple[dict, str]:
    """One free endpoint call. Returns (payload, error). Never raises."""
    if not enabled():
        return {}, why_disabled()
    if endpoint not in FREE.values() or not endpoint.startswith("/free/"):
        return {}, f"refused: {endpoint} is not a free endpoint"
    if calls_today() >= daily_cap():
        return {}, f"daily cap reached ({daily_cap()} calls, their free tier allows 300)"
    payload = {"provider": PROVIDER, "endpoint": endpoint, "maxCost": 0,
               "input": {"body": body or {}, "queryParams": query_params or {}, "pathParams": {}}}
    try:
        with client(headers={"Authorization": f"Bearer {os.environ['MONID_API_KEY']}",
                             "Content-Type": "application/json", "Accept": "application/json"},
                    timeout=30.0) as c:
            r = c.post(f"{BASE}/v1/run", json=payload)
    except Exception as e:
        return {}, f"monid request failed: {type(e).__name__}"
    _bump()
    try:
        data = r.json()
    except Exception:
        return {}, f"monid answered {r.status_code} with no JSON"
    if r.status_code >= 400:
        msg = (data or {}).get("message") or (data or {}).get("errorCode") or f"HTTP {r.status_code}"
        return {}, f"monid refused: {msg}"
    status = str((data or {}).get("status", "")).upper()
    if status and status not in ("COMPLETED",):
        return {}, f"monid run ended {status}"
    return data or {}, ""


def parse_items(payload, source: str, limit: int = 8) -> list[Item]:
    """Pull post/video-shaped dicts out of whatever Monid returned. Reads by shape, not by a
    fixed field map, because the free-run body is not documented field by field."""
    found, seen = [], set()

    def looks_like_post(d: dict) -> bool:
        keys = set(d)
        has_title = bool(d.get("title") or d.get("name") or d.get("caption"))
        has_id = bool(keys & {"url", "link", "permalink", "videoId", "video_id", "id", "shortcode"})
        return has_title and has_id and not isinstance(d.get("replies"), dict)

    def walk(node):
        if isinstance(node, dict):
            if looks_like_post(node) and len(found) < limit:
                found.append(node)
            for v in node.values():
                walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)

    walk(payload)
    items = []
    for d in found:
        title = d.get("title") or d.get("name") or d.get("caption") or ""
        url = d.get("url") or d.get("link") or d.get("permalink") or ""
        if url.startswith("/"):
            url = ("https://www.reddit.com" + url) if source == "reddit" else "https://www.youtube.com" + url
        if not url and d.get("videoId"):
            url = "https://www.youtube.com/watch?v=" + str(d["videoId"])
        if not url:
            continue
        key = url.split("?")[0].rstrip("/")
        if key in seen:
            continue
        seen.add(key)
        items.append(Item(source, str(title)[:200], url,
                          text=str(d.get("selftext") or d.get("description") or d.get("body") or "")[:1500],
                          author=str(d.get("author") or d.get("channel") or d.get("creator") or ""),
                          score=int(d.get("score") or d.get("ups") or d.get("views") or 0),
                          comments=int(d.get("num_comments") or d.get("commentCount") or 0),
                          extra={"via": "monid free tier"}))
        if len(items) >= limit:
            break
    return items


def search(query: str, source: str, limit: int = 8) -> ReaderResult:
    """Free Reddit or YouTube search through Monid. Empty result with a reason when off."""
    endpoint = FREE.get(source)
    if not endpoint:
        return ReaderResult(source, [], skipped=f"monid has no free {source} search")
    payload, err = run(endpoint, {"query": query, "limit": limit})
    if err:
        if not enabled():
            return ReaderResult(source, [], skipped=f"monid {err}")
        return ReaderResult(source, [], error=f"monid: {err}")
    items = parse_items(payload, source, limit)
    if not items:
        return ReaderResult(source, [], error="monid returned no posts this reader could parse")
    return ReaderResult(source, items, note="monid free tier fallback (hosted, 300 calls/day)")
