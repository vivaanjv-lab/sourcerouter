"""Reddit, read three ways, none of which needs a paid service.

1. REDDIT_CLIENT_ID/SECRET set: the official OAuth API (free tier), full posts and vote counts.
2. No keys (the default): Reddit's own public JSON (`/search.json`, `/<thread>.json`), the same
   payload its web front end uses. This is the path Agent-Reach's Reddit channel leans on too
   (see the credit note at the bottom of this file).
3. JSON blocked (Reddit answers datacenter IPs with 403/429; verified 2026-12-10 from this
   machine, where www and old both refused): the public Reddit archives, neither of which needs an
   account or a key - PullPush (api.pullpush.io, Pushshift's successor) and Arctic Shift
   (arctic-shift.photon-reddit.com). Both return real posts with subreddit, score and comment counts,
   which is what the web-search fallback cannot give.
4. Everything blocked: web search restricted to reddit.com threads (`site:reddit.com/r`), which gives
   titles, links and snippets but no vote counts.

Measured 2026-12-15 from this machine (a datacenter IP): Reddit's own JSON 403, PullPush 403 (a
Cloudflare challenge), Arctic Shift reachable but answering 422 "Timeout. Maybe slow down a bit",
Reddit's RSS search endpoints 404/429. So on this box only path 4 answers, and it is the one that runs.
The archive routes are here because a laptop or home connection is not blocked the way this is, and the
response always says which route served.

A script-app client id and secret, stored at ~/.config/sourcerouter/reddit.json (mode 600), add a
fourth path that runs before the JSON one: the official OAuth API with the app-only
`client_credentials` grant, which needs no user password and can only read. That is the path that
returns real vote counts and comment counts. Nothing here can post, vote or comment: the app asks
for no write scope and the code never calls a write endpoint.
Old docstring: Reddit via official OAuth (free tier). Needs REDDIT_CLIENT_ID + REDDIT_CLIENT_SECRET
(script/app credentials from reddit.com/prefs/apps). Without them the reader is skipped
and the router says so, rather than scraping."""
from __future__ import annotations
import json, os, pathlib, re, time
from urllib.parse import urlparse
from ..http import client
from ..models import Item, ReaderResult
from ..query import build, keep_relevant, note


def _read(query: str, limit: int = 8) -> ReaderResult:
    cid, sec = os.environ.get("REDDIT_CLIENT_ID"), os.environ.get("REDDIT_CLIENT_SECRET")
    if not (cid and sec):
        if creds():
            oauth = _via_oauth(query, limit)
            if oauth.items:
                return oauth
            res = _via_json(query, limit)
            if res.items:
                res.note = f"reddit oauth failed ({oauth.error}); used public JSON instead"
                return res
        else:
            oauth = ReaderResult("reddit", [], skipped="no app credentials")
            res = _via_json(query, limit)
        if res.items:
            res.note = "reddit's public JSON (no key, no login)"
            return res
        arch = _via_archive(query, limit)
        if arch.items:
            arch.note += f" (reddit's own JSON refused: {res.error})"
            return arch
        web = _via_web(query, limit)
        if web.items:
            hint = ("" if creds() else
                    f"; no Reddit app credentials at {CREDS}, so no vote counts or comments "
                    "(`sourcerouter reddit` prints the two-minute setup)")
            web.note = (f"reddit JSON refused ({res.error}) and the archives did not answer "
                        f"({arch.error}); web search restricted to reddit.com instead, so titles and "
                        f"links but no vote counts{hint}")
            return web
        from . import monid
        if monid.enabled():
            hosted = monid.search(query, "reddit", limit)
            if hosted.items:
                return hosted
            web.skipped = hosted.skipped or hosted.error
        return web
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


ARCHIVES = {
    "pullpush": "https://api.pullpush.io/reddit/search/submission",
    "arctic": "https://arctic-shift.photon-reddit.com/api/posts/search",
}
ARCHIVE_TIMEOUT = 3.5     # a blocked archive must not stall the whole reader; measured: both refuse in under 2s


def _archive_json(host: str, params: dict, timeout: float = ARCHIVE_TIMEOUT):
    """One archive call. Returns (payload, why-not) and never raises."""
    try:
        with client(timeout=timeout) as c:
            r = c.get(ARCHIVES[host], params=params)
            if r.status_code != 200:
                return None, f"{host} answered {r.status_code}"
            return r.json(), ""
    except Exception as e:
        return None, f"{host} failed ({type(e).__name__})"


def parse_archive_json(payload, limit: int = 8, via: str = "archive") -> list[Item]:
    """PullPush and Arctic Shift both mirror the Pushshift shape: {"data": [{post}, ...]}."""
    rows = (payload or {}).get("data")
    if isinstance(rows, dict):
        rows = rows.get("data") or rows.get("posts") or []
    items = []
    for d in rows or []:
        if not isinstance(d, dict) or d.get("stickied") or not d.get("title"):
            continue
        perm = d.get("permalink") or ""
        if perm:
            url = "https://www.reddit.com" + perm if perm.startswith("/") else perm
        elif d.get("id"):
            sub = d.get("subreddit") or "all"
            url = f"https://www.reddit.com/r/{sub}/comments/{d['id']}/"
        else:
            continue
        items.append(Item("reddit", d["title"], url, text=(d.get("selftext") or "")[:1500],
                          author=d.get("author") or "", created_ts=d.get("created_utc"),
                          score=int(d.get("score") or 0), comments=int(d.get("num_comments") or 0),
                          extra={"subreddit": d.get("subreddit") or "", "via": via}))
        if len(items) >= limit:
            break
    return items


def _via_pullpush(query: str, limit: int) -> ReaderResult:
    payload, why = _archive_json("pullpush", {"q": query, "size": min(limit * 3, 50),
                                              "sort": "desc", "sort_type": "score"})
    if payload is None:
        return ReaderResult("reddit", [], error=why)
    items = keep_relevant(parse_archive_json(payload, limit, "PullPush archive"), query)
    if not items:
        return ReaderResult("reddit", [], skipped="PullPush returned nothing for " + note(query, query))
    return ReaderResult("reddit", items, note="PullPush archive (no account, no key; vote counts are the archive's snapshot)")


def _via_arctic(query: str, limit: int) -> ReaderResult:
    # Arctic Shift requires a subreddit or an author with a text query; "all" is the widest it takes.
    payload, why = _archive_json("arctic", {"subreddit": "all", "query": query,
                                            "limit": min(limit * 3, 50), "sort": "desc"})
    if payload is None:
        return ReaderResult("reddit", [], error=why)
    items = keep_relevant(parse_archive_json(payload, limit, "Arctic Shift archive"), query)
    if not items:
        return ReaderResult("reddit", [], skipped="Arctic Shift returned nothing for " + note(query, query))
    return ReaderResult("reddit", items, note="Arctic Shift archive (no account, no key)")


def _via_archive(query: str, limit: int) -> ReaderResult:
    """Try the archives in order and return the first that answers with threads."""
    reasons = []
    for fn in (_via_pullpush, _via_arctic):
        res = fn(query, limit)
        if res.items:
            if reasons:
                res.note += f" (tried first: {'; '.join(reasons)})"
            return res
        reasons.append(res.error or res.skipped)
    return ReaderResult("reddit", [], error="; ".join(r for r in reasons if r))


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


JSON_HOSTS = ("https://www.reddit.com", "https://old.reddit.com")
OAUTH_HOST = "https://oauth.reddit.com"
TOKEN_URL = "https://www.reddit.com/api/v1/access_token"
CREDS = pathlib.Path(os.environ.get("SOURCEROUTER_REDDIT_CREDS")
                     or (pathlib.Path.home() / ".config" / "sourcerouter" / "reddit.json"))
_TOKEN = {"value": "", "exp": 0.0}


SETUP = (
    "create a free Reddit app: reddit.com/prefs/apps -> 'create another app' -> type 'script', "
    "redirect uri http://localhost:8080 (the form requires one even though app-only reads never "
    "redirect) -> create. The client id is the short string under the app name, the secret is on the "
    "line starting 'secret'. Then write both to {path} as "
    '{{"client_id": "...", "client_secret": "..."}} and chmod 600 it.'
)


def setup_hint() -> str:
    """The exact steps and the exact path, so a reader can fix it without reading the README."""
    return SETUP.format(path=CREDS)


def diagnose() -> dict:
    """What is wrong with the Reddit app credentials, if anything, in one call.

    The reader degrades to public JSON, then to the archives, then to web search, and says so - but a
    user who wants vote counts needs to know whether the file is missing, malformed or rejected, which
    are three different fixes."""
    out = {"path": str(CREDS), "exists": CREDS.exists(), "parsed": False, "fields": [],
           "token": "", "ok": False, "hint": ""}
    if not out["exists"]:
        out["token"] = "no credentials file"
        out["hint"] = setup_hint()
        return out
    try:
        d = json.loads(CREDS.read_text())
        out["parsed"] = isinstance(d, dict)
    except Exception as e:
        out["token"] = f"the file is not valid JSON ({type(e).__name__})"
        out["hint"] = setup_hint()
        return out
    c = creds()
    out["fields"] = sorted(c)
    if not c:
        out["token"] = "the file is missing client_id or client_secret"
        out["hint"] = setup_hint()
        return out
    tok = _token()
    if tok:
        out["token"] = "the token exchange succeeded"
        out["ok"] = True
        return out
    out["token"] = "the token exchange was refused (client id or secret rejected)"
    out["hint"] = ("check the app type is 'script' and that the client id is the short string under the "
                   "app name, not the app's display name. " + setup_hint())
    return out


def creds() -> dict:
    """App credentials from ~/.config/sourcerouter/reddit.json, or {} when there are none."""
    try:
        d = json.loads(CREDS.read_text())
    except Exception:
        return {}
    cid = d.get("client_id") or d.get("id") or ""
    sec = d.get("client_secret") or d.get("secret") or ""
    if not (cid and sec):
        return {}
    return {"client_id": cid, "client_secret": sec,
            "user_agent": d.get("user_agent") or "sourcerouter/0.3 (read-only research reader)"}


def _token() -> str:
    """App-only OAuth token (client_credentials). Cached until shortly before it expires."""
    if _TOKEN["value"] and time.time() < _TOKEN["exp"] - 60:
        return _TOKEN["value"]
    c = creds()
    if not c:
        return ""
    with client(timeout=20.0) as cl:
        r = cl.post(TOKEN_URL, data={"grant_type": "client_credentials"},
                    auth=(c["client_id"], c["client_secret"]),
                    headers={"User-Agent": c["user_agent"]})
        if r.status_code in (401, 403):
            raise RuntimeError(f"Reddit refused the app credentials (HTTP {r.status_code}). "
                               f"Check the app type is 'script'. {setup_hint()}")
        r.raise_for_status()
        d = r.json()
    tok = d.get("access_token") or ""
    _TOKEN["value"] = tok
    _TOKEN["exp"] = time.time() + float(d.get("expires_in") or 3600)
    return tok


def _oauth_get(path: str, params: dict | None = None):
    tok = _token()
    if not tok:
        return None, "no reddit app credentials"
    c = creds()
    try:
        with client(timeout=20.0) as cl:
            r = cl.get(OAUTH_HOST + path, params=params,
                       headers={"Authorization": f"bearer {tok}", "User-Agent": c["user_agent"]})
            if r.status_code == 200:
                return r.json(), ""
            return None, f"oauth.reddit.com answered {r.status_code}"
    except Exception as e:
        return None, f"oauth.reddit.com failed ({type(e).__name__})"


def _via_oauth(query: str, limit: int) -> ReaderResult:
    payload, why = _oauth_get("/search", {"q": query, "limit": limit, "sort": "relevance",
                                          "type": "link", "raw_json": 1})
    if payload is None:
        return ReaderResult("reddit", [], error=why)
    items = parse_search_json(payload, limit)
    if not items:
        return ReaderResult("reddit", [], error="reddit oauth returned no posts")
    return ReaderResult("reddit", items, note="reddit oauth api with app credentials (read-only)")


def parse_search_json(payload, limit: int = 8) -> list[Item]:
    """Search payload shape: {"data": {"children": [{"data": {...post fields...}}]}}."""
    items = []
    for ch in ((payload or {}).get("data") or {}).get("children") or []:
        d = ch.get("data") or {}
        if d.get("stickied") or not d.get("title") or not d.get("permalink"):
            continue
        items.append(Item("reddit", d["title"], "https://www.reddit.com" + d["permalink"],
                          text=(d.get("selftext") or "")[:1500], author=d.get("author", ""),
                          created_ts=d.get("created_utc"), score=int(d.get("score") or 0),
                          comments=int(d.get("num_comments") or 0),
                          extra={"subreddit": d.get("subreddit"), "via": "reddit json"}))
        if len(items) >= limit:
            break
    return items


def parse_thread_json(payload, max_comments: int = 8) -> dict:
    """Thread payload is a two-element list: [post listing, comment listing]."""
    out = {"title": "", "text": "", "comments": []}
    try:
        post = payload[0]["data"]["children"][0]["data"]
        out["title"] = post.get("title", "")
        out["text"] = (post.get("selftext") or "")[:3000]
        out["author"] = post.get("author", "")
        out["score"] = post.get("score", 0)
    except Exception:
        return out

    def walk(children, depth=0):
        for ch in children or []:
            d = ch.get("data") or {}
            if d.get("body") and len(out["comments"]) < max_comments:
                out["comments"].append({"author": d.get("author", ""), "score": d.get("score", 0),
                                        "body": d["body"][:600]})
            if depth < 1 and d.get("replies"):
                walk((d["replies"].get("data") or {}).get("children"), depth + 1)

    try:
        walk(payload[1]["data"]["children"])
    except Exception:
        pass
    return out


def _json_get(path: str, params: dict | None = None):
    """First host that answers 200 with JSON. Reddit refuses some networks outright, so a
    non-200 is a normal outcome here, not an error to raise."""
    last = ""
    for host in JSON_HOSTS:
        try:
            with client(timeout=15.0) as c:
                r = c.get(host + path, params=params)
                if r.status_code == 200:
                    return r.json(), ""
                last = f"{host} answered {r.status_code}"
        except Exception as e:
            last = f"{host} failed ({type(e).__name__})"
    return None, last


def _via_json(query: str, limit: int) -> ReaderResult:
    payload, why = _json_get("/search.json", {"q": query, "limit": limit, "sort": "relevance", "raw_json": 1})
    if payload is None:
        return ReaderResult("reddit", [], error=why)
    items = parse_search_json(payload, limit)
    if not items:
        return ReaderResult("reddit", [], error="reddit json returned no posts")
    return ReaderResult("reddit", items)


def thread(url: str) -> dict:
    """A post plus its top comments through the public JSON. {} when Reddit refuses."""
    u = url.split("?")[0].rstrip("/")
    if not THREAD.match(u):
        return {}
    payload, _ = _json_get(u + ".json", {"raw_json": 1, "limit": 50})
    if isinstance(payload, list):
        return parse_thread_json(payload)
    payload, _ = _oauth_get(urlparse(u).path, {"raw_json": 1, "limit": 50})
    if isinstance(payload, list):
        return parse_thread_json(payload)
    return {}


# Credit: the idea of reading Reddit and YouTube without any key or login comes from
# Panniantong/Agent-Reach (MIT licensed, https://github.com/Panniantong/Agent-Reach), whose
# reddit and youtube channels do the same job through a browser/yt-dlp. No code is copied
# here; the parsing and fallbacks above are written against the payloads themselves.


def read(query: str, limit: int = 8) -> ReaderResult:
    """Search the terms worth searching for, and never come back empty without saying so."""
    built = build(query)
    res = _read(built, limit)
    if not res.items and not res.error:
        why = note(query, built)
        res.skipped = f"no Reddit threads matched: {why}" + (f"; {res.skipped}" if res.skipped else "")
    return res
