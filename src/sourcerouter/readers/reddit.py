"""Reddit, as far as a keyless reader can get in December 2026, and it says which route served.

What Reddit closed, in order: unauthenticated `.json` was announced closed 2026-05-28, Old Reddit went
behind a login in July 2026, new public API access ended 2026-10-31, and RSS feeds were retired
2026-11-13 ("no replacement" outside communities you moderate). Apps created before November 2025 still
work; apps that do not register by 2027-01-12 start losing access, and the public API closes in March
2027. So there is no longer a keyless route to Reddit's own search.

What this reader tries, in order:

1. Credentials (REDDIT_CLIENT_ID/SECRET, or the file at ~/.config/sourcerouter/reddit.json): the
   official OAuth API, app-only `client_credentials` grant, which needs no password and can only read.
   This is the only route that returns live vote and comment counts, and it needs an app made before
   November 2025.
2. No credentials: Reddit's public JSON (`/search.json`). Kept first because it is the cheapest and it
   is the route that works on networks Reddit has not closed the door on; measured 2026-12-16 it
   answers 403.
3. The public archives, neither of which needs an account: PullPush (api.pullpush.io, Pushshift's
   successor) and Arctic Shift (arctic-shift.photon-reddit.com). Both return real posts with subreddit,
   score and comment counts. Arctic Shift's own docs say its keyword search only works when narrowed by
   subreddit or author, and that a keyword search over everything times out, so it is only asked when
   the question names a subreddit (`r/python ...`); with one it is retried once on a 429 and once more
   with a 90-day window before it gives up.
4. Web search restricted to reddit.com threads: titles, links and snippets, no votes, no comments.

Every route that serves sets `note` (how it was read) and `gaps` (what that route cannot give), and the
run's verdict carries the gaps under "not checked", so a thin answer never looks like a full one.

Measured 2026-12-16 from this machine (a datacenter IP): Reddit JSON 403, PullPush 403 or a read
timeout, Arctic Shift 422 "Timeout. Maybe slow down a bit" even for its own documented example URL, so
the refusal is this network and not the parameters. On this box only route 4 answers. The other
routes are here because a home connection is not blocked the way this is; `sourcerouter reddit "a
question"` runs each route on its own and prints which answered and why the others did not, which is the
test to run on a residential IP.

Nothing here can post, vote or comment: the app asks for no write scope and the code never calls a
write endpoint."""
from __future__ import annotations
import json, os, pathlib, re, time
from datetime import date, timedelta
from urllib.parse import urlparse
from ..http import client
from ..models import Item, ReaderResult
from ..query import build, keep_relevant, note


# What each route did in this process. A route that refused is not asked again, because the cost of
# asking is a timeout every question pays for (measured 2026-12-16: Reddit was 10.5 s of an 11.8 s run
# on a question that had nothing to do with Reddit). A route that served is remembered too: that is what
# makes Reddit worth asking when the router did not plan for it.
_REFUSED: dict[str, str] = {}
_WORKED: dict[str, str] = {}


def reset_session() -> None:
    """Forget what the routes did. A new process starts empty anyway; this is for tests and for a caller
    that knows the network changed (a VPN, a different machine)."""
    _REFUSED.clear()
    _WORKED.clear()


def known_good() -> bool:
    """Whether any Reddit route has returned something in this process."""
    return bool(_WORKED)


def refused() -> dict:
    """Route -> the reason it was refused, for a caller that wants to say why Reddit was not asked."""
    return dict(_REFUSED)


def _remember(route: str, res: ReaderResult) -> ReaderResult:
    if res.items:
        _WORKED[route] = res.note or route
        _REFUSED.pop(route, None)
    elif res.error:                     # a refusal or a failure, not "nothing matched"
        _REFUSED[route] = res.error
    return res


def _route(route: str, fn, query: str, limit: int) -> ReaderResult:
    """Run one route unless it already refused in this process, and remember what it did."""
    why = _REFUSED.get(route)
    if why:
        return ReaderResult("reddit", [], skipped=f"{route} refused earlier in this run ({why})")
    return _remember(route, fn(query, limit))


def _read(query: str, limit: int = 8) -> ReaderResult:
    cid, sec = os.environ.get("REDDIT_CLIENT_ID"), os.environ.get("REDDIT_CLIENT_SECRET")
    if not (cid and sec):
        oauth = (_route("oauth", _via_oauth, query, limit) if creds()
                 else ReaderResult("reddit", [], skipped="no app credentials"))
        if oauth.items:
            return oauth
        res = _route("json", _via_json, query, limit)
        if res.items:
            res.note = ("reddit oauth failed (" + oauth.error + "); used public JSON instead"
                        if oauth.error else "reddit's public JSON (no key, no login)")
            return res
        arch = _via_archive(query, limit)
        if arch.items:
            arch.note += f" (reddit's own JSON refused: {res.error or res.skipped})"
            return arch
        web = _route("web", _via_web, query, limit)
        if web.items:
            hint = ("" if creds() else
                    f"; no Reddit app credentials at {CREDS}, so no vote counts or comments, and Reddit "
                    "no longer issues new ones (`sourcerouter reddit` prints the state of it)")
            web.note = (f"reddit JSON refused ({res.error or res.skipped}) and the archives did not answer "
                        f"({arch.error or arch.skipped}); web search restricted to reddit.com instead, so "
                        f"titles and links but no vote counts{hint}")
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
ARCHIVE_TIMEOUT = 3.0     # a blocked archive must not stall the whole reader; measured: both refuse in under 2s
JSON_TIMEOUT = 4.0        # per host, two hosts. Reddit answers 403 in about 0.3 s when it answers at all,
                          # and a route that hangs must not cost a question 15 s per host (was 15.0)
THREAD_TIMEOUT = 5.0      # reading one thread for the disagreement check, same reasoning
ARCTIC_WINDOW_DAYS = 90   # its docs: a keyword search over everything times out, a narrow window answers
ARCTIC_BACKOFF_S = 1.5    # one pause on a 429, then the narrowed retry; not a retry loop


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


SUBREDDIT = re.compile(r"\br/([A-Za-z0-9_]{2,21})\b", re.I)


def subreddit_in(query: str) -> str:
    """The subreddit a question names, if it names one. Arctic Shift needs it to search by keyword."""
    m = SUBREDDIT.search(query or "")
    return m.group(1) if m else ""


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
    res = ReaderResult("reddit", items, note="PullPush archive (no account, no key; vote counts are the archive's snapshot)")
    res.gaps = "Reddit comment bodies: the archive returns the posts, not their comment threads"
    return res


def _via_arctic(query: str, limit: int) -> ReaderResult:
    """Arctic Shift, asked the way its docs say to ask: a subreddit, or it does not answer.

    Its keyword search "only works with a subreddit or an author parameter", and a keyword search over
    everything answers 422 "Timeout. Maybe slow down a bit" - which is what this reader used to send.
    So a question that names no subreddit is not sent at all, and one that does is retried once on a 429
    and once more inside a 90-day window before giving up."""
    sub = subreddit_in(query)
    if not sub:
        return ReaderResult("reddit", [], skipped=(
            "Arctic Shift needs a subreddit to narrow a keyword search and the question names none "
            "(its docs: keyword search only works with a subreddit or an author)"))
    terms = SUBREDDIT.sub(" ", query).strip() or query
    params = {"subreddit": sub, "query": terms, "limit": min(limit * 3, 50), "sort": "desc"}
    payload, why = _archive_json("arctic", params)
    if payload is None and "429" in why:
        time.sleep(ARCTIC_BACKOFF_S)
        payload, why = _archive_json("arctic", params)
    narrowed = ""
    if payload is None:
        after = (date.today() - timedelta(days=ARCTIC_WINDOW_DAYS)).isoformat()
        payload, why2 = _archive_json("arctic", dict(params, after=after, limit=min(limit, 25)))
        if payload is None:
            return ReaderResult("reddit", [], error=f"Arctic Shift refused r/{sub} ({why}) and refused it "
                                                    f"again narrowed to {ARCTIC_WINDOW_DAYS} days ({why2})")
        narrowed = f"; it only answered narrowed to the last {ARCTIC_WINDOW_DAYS} days"
    items = keep_relevant(parse_archive_json(payload, limit, "Arctic Shift archive"), query)
    if not items:
        return ReaderResult("reddit", [], skipped=f"Arctic Shift has nothing in r/{sub} for " + note(query, query))
    res = ReaderResult("reddit", items, note=f"Arctic Shift archive, r/{sub} (no account, no key{narrowed})")
    res.gaps = "Reddit comment bodies: the archive returns the posts, not their comment threads"
    return res


def _via_archive(query: str, limit: int) -> ReaderResult:
    """Try the archives in order and return the first that answers with threads."""
    reasons = []
    for name, fn in (("pullpush", _via_pullpush), ("arctic", _via_arctic)):
        res = _route(name, fn, query, limit)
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
    res = ReaderResult("reddit", items, skipped="" if items else "no Reddit threads found via web search")
    if items:
        res.gaps = "Reddit vote counts and comment bodies: web search returns titles and snippets only"
    return res


JSON_HOSTS = ("https://www.reddit.com", "https://old.reddit.com")
OAUTH_HOST = "https://oauth.reddit.com"
TOKEN_URL = "https://www.reddit.com/api/v1/access_token"
CREDS = pathlib.Path(os.environ.get("SOURCEROUTER_REDDIT_CREDS")
                     or (pathlib.Path.home() / ".config" / "sourcerouter" / "reddit.json"))
_TOKEN = {"value": "", "exp": 0.0}


SETUP = (
    "Reddit stopped issuing new client ids: self-service app creation closed in November 2025 and new "
    "public API requests ended 2026-10-31, so reddit.com/prefs/apps no longer creates a usable app. An "
    "app you already have still works, and apps that have not registered with Reddit start losing access "
    "on 2027-01-12. If you have one, the client id is the short string under the app name and the secret "
    "is on the line starting 'secret'; write both to {path} as "
    '{{"client_id": "...", "client_secret": "..."}} and chmod 600 it. If you have none, there is no free '
    "replacement: the keyless routes are the public archives and web search, with no vote or comment "
    "counts."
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


def _json_get(path: str, params: dict | None = None, timeout: float = JSON_TIMEOUT):
    """First host that answers 200 with JSON. Reddit refuses some networks outright, so a
    non-200 is a normal outcome here, not an error to raise."""
    last = ""
    for host in JSON_HOSTS:
        try:
            with client(timeout=timeout) as c:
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
    """A post plus its top comments through the public JSON. {} when Reddit refuses.

    Skips a route that already refused in this process: the disagreement check reads up to four results
    per question, and paying the same refusal four times is how a blocked network turns into a slow one."""
    u = url.split("?")[0].rstrip("/")
    if not THREAD.match(u):
        return {}
    if "json" not in _REFUSED:
        payload, why = _json_get(u + ".json", {"raw_json": 1, "limit": 50}, THREAD_TIMEOUT)
        if isinstance(payload, list):
            return parse_thread_json(payload)
        _REFUSED["json"] = why or "thread JSON refused"
    if "oauth" in _REFUSED:
        return {}
    payload, why = _oauth_get(urlparse(u).path, {"raw_json": 1, "limit": 50})
    if isinstance(payload, list):
        return parse_thread_json(payload)
    if why:
        _REFUSED["oauth"] = why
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


def probe(query: str, limit: int = 5) -> dict:
    """Run every Reddit route on its own and report each one, so a user can test their own network.

    The reader normally stops at the first route that answers, which is right for a research run and
    useless for answering "does Reddit work from here, and if not why not". This runs them all, in the
    order the reader would try them, and keeps the reason each one failed."""
    built = build(query)
    out = {"query": query, "asked": built, "routes": [], "served": "", "gaps": "",
           "credentials": bool(creds())}
    routes = [("oauth", lambda q, n: _via_oauth(q, n), True),
              ("json", _via_json, False),
              ("pullpush", _via_pullpush, False),
              ("arctic", _via_arctic, False),
              ("web", _via_web, False)]
    for name, fn, needs_creds in routes:
        if needs_creds and not out["credentials"]:
            out["routes"].append({"route": name, "ok": False, "items": 0, "ms": 0,
                                  "skipped": "no Reddit app credentials (see `sourcerouter reddit`)"})
            continue
        t0 = time.time()
        try:
            res = fn(built, limit)
        except Exception as e:
            out["routes"].append({"route": name, "ok": False, "items": 0,
                                  "ms": int((time.time() - t0) * 1000),
                                  "error": f"{type(e).__name__}: {e}"})
            continue
        row = {"route": name, "ok": bool(res.items), "items": len(res.items),
               "ms": int((time.time() - t0) * 1000), "titles": [i.title for i in res.items[:3]]}
        for k in ("note", "error", "skipped", "gaps"):
            if getattr(res, k, ""):
                row[k] = getattr(res, k)
        out["routes"].append(row)
        if res.items and not out["served"]:
            out["served"], out["gaps"] = name, res.gaps
    return out


def probe_text(p: dict) -> str:
    """The probe as a person reads it: one line per route, then what answered and what it cannot give."""
    L = [f"Reddit from this machine, route by route (asked: {p['asked']})", ""]
    for r in p["routes"]:
        why = r.get("note") or r.get("error") or r.get("skipped") or ""
        L.append(f"  {r['route']:<9} {r['items']:>2} item(s)  {r['ms']:>5} ms  {why}")
        for t in r.get("titles", [])[:2]:
            L.append(f"              - {t[:96]}")
    L.append("")
    if p["served"]:
        L.append(f"answered by: {p['served']}")
        if p["gaps"]:
            L.append(f"cannot give: {p['gaps']}")
    else:
        L.append("no route answered from this machine. That is the honest answer, not an empty result: "
                 "Reddit's own endpoints refuse datacenter IPs, and a home connection may not be refused. "
                 "Run this same command there before concluding Reddit is broken.")
    return "\n".join(L)
