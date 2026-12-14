"""YouTube: search results and video details with no API key, no login and no browser.

How it reads: YouTube's own pages carry the same JSON its front end uses
(`ytInitialData` on a search page, `ytInitialPlayerResponse` on a watch page), so we
fetch the HTML once and parse that blob. Nothing here signs in, and nothing needs a key.
If `yt-dlp` happens to be installed, `transcript()` uses it for captions; without it the
transcript is reported as skipped rather than guessed.

Credit: the approach (read the site's own payloads, use yt-dlp for captions when it is
available) follows Panniantong/Agent-Reach, MIT licensed,
https://github.com/Panniantong/Agent-Reach. No code is copied from it; the parser below
is ours and is written against the payload shape, not against their source.
"""
from __future__ import annotations
import json, re
from ..http import client
from ..models import Item, ReaderResult
from ..query import note, relaxations

BROWSER_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/122.0 Safari/537.36")
WATCH = re.compile(r"(?:v=|youtu\.be/|/shorts/|/embed/)([A-Za-z0-9_-]{11})")


def _blob(html: str, name: str):
    """Pull `var <name> = {...};` out of a page without a full JS parser."""
    i = html.find(name)
    if i < 0:
        return None
    i = html.find("{", i)
    if i < 0:
        return None
    depth, in_str, esc = 0, False, False
    for j in range(i, len(html)):
        ch = html[j]
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
        elif ch == '"':
            in_str = True
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                try:
                    return json.loads(html[i:j + 1])
                except Exception:
                    return None
    return None


def _walk(node, key):
    """Yield every dict stored under `key` anywhere in the payload."""
    if isinstance(node, dict):
        for k, v in node.items():
            if k == key and isinstance(v, dict):
                yield v
            yield from _walk(v, key)
    elif isinstance(node, list):
        for v in node:
            yield from _walk(v, key)


def _runs(obj) -> str:
    if not isinstance(obj, dict):
        return ""
    if "simpleText" in obj:
        return obj["simpleText"]
    return "".join(r.get("text", "") for r in obj.get("runs", []) if isinstance(r, dict))


def parse_search(payload, limit: int = 8) -> list[Item]:
    """videoRenderer nodes out of a YouTube search payload."""
    out, seen = [], set()
    for v in _walk(payload, "videoRenderer"):
        vid = v.get("videoId")
        if not vid or vid in seen:
            continue
        seen.add(vid)
        title = _runs(v.get("title")) or "untitled"
        channel = _runs(v.get("ownerText")) or _runs(v.get("longBylineText"))
        views = _runs(v.get("viewCountText"))
        published = _runs(v.get("publishedTimeText"))
        length = _runs(v.get("lengthText"))
        desc = ""
        for s in v.get("detailedMetadataSnippets") or []:
            desc += _runs((s or {}).get("snippetText"))
        out.append(Item("youtube", title, f"https://www.youtube.com/watch?v={vid}",
                        text=" ".join(x for x in (desc, views, published) if x)[:600],
                        author=channel, extra={"video_id": vid, "length": length,
                                               "views": views, "published": published}))
        if len(out) >= limit:
            break
    return out


def parse_video(player) -> dict:
    """videoDetails out of a watch page's ytInitialPlayerResponse, when the page served one.
    YouTube answers datacenter IPs with LOGIN_REQUIRED and no videoDetails at all, so this is
    a bonus, not the primary source. Verified 2026-12-10: same page, status LOGIN_REQUIRED,
    reason "Sign in to confirm you're not a bot"."""
    d = (player or {}).get("videoDetails") or {}
    if not d.get("videoId"):
        return {}
    return {"video_id": d["videoId"], "title": d.get("title", ""), "author": d.get("author", ""),
            "views": d.get("viewCount", ""), "length_s": d.get("lengthSeconds", ""),
            "description": (d.get("shortDescription") or "")[:1500],
            "keywords": (d.get("keywords") or [])[:12]}


def parse_watch_data(data) -> dict:
    """Title, channel, publish date, views and description from a watch page's ytInitialData.
    This is what still works when the player itself is gated."""
    out = {}
    prim = next(iter(_walk(data, "videoPrimaryInfoRenderer")), None) or {}
    if prim:
        out["title"] = _runs(prim.get("title"))
        out["date"] = _runs(prim.get("dateText"))
        views = prim.get("viewCount") or {}
        out["views"] = _runs(views.get("videoViewCountRenderer", {}).get("viewCount")) or _runs(views)
    sec = next(iter(_walk(data, "videoSecondaryInfoRenderer")), None) or {}
    if sec:
        owner = (sec.get("owner") or {}).get("videoOwnerRenderer", {})
        out["author"] = _runs(owner.get("title"))
        out["description"] = _runs(sec.get("attributedDescription"))[:1500]
    return {k: v for k, v in out.items() if v}


def search(query: str, limit: int = 8) -> ReaderResult:
    tries = relaxations(query)
    qq = tries[0]
    try:
        with client(headers={"User-Agent": BROWSER_UA, "Accept": "text/html",
                             "Accept-Language": "en-US,en;q=0.9"}, timeout=20.0) as c:
            items, used = [], qq
            for candidate in tries:
                r = c.get("https://www.youtube.com/results", params={"search_query": candidate})
                r.raise_for_status()
                payload = _blob(r.text, "ytInitialData")
                if payload is None:
                    return ReaderResult("youtube", [], error=f"couldn't read YouTube ({candidate!r}): no ytInitialData in the page")
                items = parse_search(payload, limit)
                used = candidate
                if items:
                    break
            if not items:
                return ReaderResult("youtube", [], skipped="no YouTube videos matched: " + note(query, used)
                                    + " (its search page had no video results, which is also what it does "
                                      "when it throttles a burst of requests)")
            return ReaderResult("youtube", items)
    except Exception as e:
        return ReaderResult("youtube", [], error=f"couldn't read YouTube: {type(e).__name__}")


def video(url_or_id: str) -> dict:
    """Title, channel, date, views and description for one video. Empty dict on failure."""
    m = WATCH.search(url_or_id or "")
    vid = m.group(1) if m else (url_or_id if re.fullmatch(r"[A-Za-z0-9_-]{11}", url_or_id or "") else "")
    if not vid:
        return {}
    try:
        with client(headers={"User-Agent": BROWSER_UA, "Accept": "text/html",
                             "Accept-Language": "en-US,en;q=0.9"}, timeout=20.0) as c:
            r = c.get(f"https://www.youtube.com/watch?v={vid}")
            r.raise_for_status()
            out = parse_watch_data(_blob(r.text, "ytInitialData"))
            det = parse_video(_blob(r.text, "ytInitialPlayerResponse"))
            for k, v in det.items():
                out.setdefault(k, v)
            out["video_id"] = vid
            return out
    except Exception:
        return {}


def transcript(url_or_id: str, max_chars: int = 8000) -> dict:
    """Captions through yt-dlp when it is installed. Never installs anything."""
    m = WATCH.search(url_or_id or "")
    vid = m.group(1) if m else url_or_id
    if not re.fullmatch(r"[A-Za-z0-9_-]{11}", vid or ""):
        return {"error": "not a YouTube video id or link"}
    import shutil, subprocess, sys, tempfile, os
    if not shutil.which("yt-dlp") and not _module("yt_dlp"):
        return {"skipped": "transcript needs yt-dlp (pip install yt-dlp); nothing else is downloaded"}
    cmd = ([shutil.which("yt-dlp")] if shutil.which("yt-dlp") else [sys.executable, "-m", "yt_dlp"])
    with tempfile.TemporaryDirectory() as d:
        try:
            subprocess.run(cmd + ["--skip-download", "--write-auto-subs", "--write-subs", "--sub-langs", "en.*",
                                  "--sub-format", "vtt", "-o", os.path.join(d, "%(id)s.%(ext)s"),
                                  f"https://www.youtube.com/watch?v={vid}"],
                           capture_output=True, timeout=90, check=False)
            for f in os.listdir(d):
                if f.endswith(".vtt"):
                    return {"text": vtt_to_text(open(os.path.join(d, f), encoding="utf-8", errors="replace").read())[:max_chars]}
            return {"skipped": "no English captions published for this video"}
        except Exception as e:
            return {"error": f"transcript failed: {type(e).__name__}"}


def _module(name: str) -> bool:
    import importlib.util
    return importlib.util.find_spec(name) is not None


VTT_TIME = re.compile(r"^(?:\d{2,}:)?\d{2}:\d{2}\.\d{3}\s+-->\s+(?:\d{2,}:)?\d{2}:\d{2}\.\d{3}")
TAG = re.compile(r"<[^>]+>")


def vtt_to_text(vtt: str) -> str:
    """Plain text from WebVTT: drop headers, cue timings and tags, collapse repeats."""
    out, in_cue = [], False
    for line in vtt.splitlines():
        s = line.strip()
        if not s:
            in_cue = False
            continue
        if VTT_TIME.match(s):
            in_cue = True
            continue
        if not in_cue or s.startswith(("WEBVTT", "NOTE", "STYLE", "REGION", "Kind:", "Language:")):
            continue
        s = TAG.sub("", s).replace("&amp;", "&").replace("&#39;", "'").replace("&quot;", '"').strip()
        if s and (not out or out[-1] != s):
            out.append(s)
    return "\n".join(out)


def read(query: str, limit: int = 8) -> ReaderResult:
    res = search(query, limit)
    if res.items:
        return res
    from . import monid
    if monid.enabled():
        hosted = monid.search(query, "youtube", limit)
        if hosted.items:
            return hosted
        res.skipped = hosted.skipped or hosted.error
    return res
