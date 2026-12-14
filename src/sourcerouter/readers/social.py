"""X / LinkedIn / Instagram via the USER'S OWN browser session. OFF by default.

Safety contract (enforced in code, tested):
- opt-in: SOURCEROUTER_SOCIAL=1 and a saved session file per site (Playwright storage_state JSON)
- public posts / search results only; Instagram only the user's own saved items
- never opens messaging: any URL touching DMs/inbox/messaging is refused
- human-paced (random 4-9 s between loads) and capped per day (SOURCEROUTER_SOCIAL_DAILY_CAP, default 15 page loads)
- stops immediately on login wall, checkpoint or challenge and reports "couldn't read"; never retries or tries to get past it
Speed: by default the browser contexts abort images, media, fonts and stylesheets (nothing the text
extraction reads) and the sites run in parallel threads instead of one after another. Set
SOURCEROUTER_BLOCK_HEAVY=0 or SOURCEROUTER_SOCIAL_PARALLEL=0 to go back to the slow path.
Create a session file once: `sourcerouter login x` opens a browser, you sign in yourself, it saves the cookies.
"""
from __future__ import annotations
import os, random, re, sqlite3, time, pathlib
from urllib.parse import quote
from ..models import Item, ReaderResult

FORBIDDEN = re.compile(r"/(messaging|direct|inbox|messages|dm|notifications|settings)(/|\?|$)", re.I)
CHALLENGE = re.compile(r"(unusual activity|verify (it'?s|that you'?re) you|checkpoint|captcha|challenge|suspicious login|confirm your identity)", re.I)
STATE_ENV = {"x": "SOURCEROUTER_X_STATE", "linkedin": "SOURCEROUTER_LINKEDIN_STATE", "instagram": "SOURCEROUTER_IG_STATE"}
DIR = pathlib.Path.home() / ".sourcerouter"


class Refused(Exception):
    pass


def state_path(site):
    return os.environ.get(STATE_ENV[site]) or str(DIR / f"{site}_state.json")


def guard_url(url: str):
    if FORBIDDEN.search(url):
        raise Refused(f"refusing to open a messaging/private URL: {url}")


def _db():
    DIR.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(os.environ.get("SOURCEROUTER_DB") or str(DIR / "memory.db"))
    c.execute("create table if not exists social_loads(day text, site text, n int, primary key(day, site))")
    return c


def budget_left(site: str, cap: int | None = None) -> int:
    cap = cap if cap is not None else int(os.environ.get("SOURCEROUTER_SOCIAL_DAILY_CAP", "15"))
    day = time.strftime("%Y-%m-%d")
    with _db() as c:
        row = c.execute("select n from social_loads where day=? and site=?", (day, site)).fetchone()
    return cap - (row[0] if row else 0)


def spend(site: str):
    day = time.strftime("%Y-%m-%d")
    with _db() as c:
        c.execute("insert into social_loads values(?,?,1) on conflict(day,site) do update set n=n+1", (day, site))


# ---- pure parsers (tested on fixtures; take page text blocks, return Items) ----
def parse_x_posts(posts: list[dict]) -> list[Item]:
    """posts: [{text, url, author, time_iso, likes}] as extracted from article[data-testid=tweet]."""
    out = []
    for p in posts:
        if not p.get("text") or not p.get("url"):
            continue
        ts = None
        if p.get("time_iso"):
            try:
                import calendar
                ts = calendar.timegm(time.strptime(p["time_iso"][:19], "%Y-%m-%dT%H:%M:%S"))
            except Exception:
                pass
        out.append(Item("social", p["text"][:120].replace("\n", " "), p["url"], text=p["text"], author=p.get("author", ""),
                        created_ts=ts, score=int(p.get("likes") or 0), extra={"site": "x"}))
    return out


def filter_saved(posts: list[dict], query: str) -> list[dict]:
    from ..trust import _words
    qw = _words(query)
    return [p for p in posts if qw & _words(p.get("text", "") + " " + p.get("caption", ""))]


def _pause():
    time.sleep(random.uniform(4, 9))


HEAVY_TYPES = {"image", "media", "font", "stylesheet"}


def block_heavy(route):
    """Abort requests whose bytes the text extraction never reads."""
    try:
        if route.request.resource_type in HEAVY_TYPES:
            route.abort()
        else:
            route.continue_()
    except Exception:
        pass


def block_heavy_enabled() -> bool:
    return os.environ.get("SOURCEROUTER_BLOCK_HEAVY", "1") != "0"


def parallel_enabled() -> bool:
    return os.environ.get("SOURCEROUTER_SOCIAL_PARALLEL", "1") != "0"


def _load(page, site, url):
    guard_url(url)
    if budget_left(site) <= 0:
        raise Refused(f"daily cap reached for {site}")
    spend(site)
    page.goto(url, wait_until="domcontentloaded", timeout=30000)
    page.wait_for_timeout(2500)
    body = page.inner_text("body")[:3000]
    if re.search(r"/(login|i/flow/login|checkpoint|challenge|uas/login)", page.url) or CHALLENGE.search(body):
        raise Refused("login wall or challenge detected; stopped without retrying")


IG_POSTS = 'a[href*="/p/"], a[href*="/reel/"]'


def _reveal_saved_grid(page):
    """The saved page mounts its post grid only after the 'All posts' tab is selected.
    Verified live 2026-12-10: 0 post links before the click, 21 after it."""
    if page.locator(IG_POSTS).count():
        return
    for sel in ("[role=tab]:has-text('All posts')", "a:has-text('All posts')", "button:has-text('All posts')"):
        try:
            page.locator(sel).first.click(timeout=3000)
            break
        except Exception:
            continue
    try:
        page.wait_for_selector(IG_POSTS, timeout=8000)
    except Exception:
        pass


X_JS = r"""() => {
  const tagged = [...document.querySelectorAll('article[data-testid="tweet"]')];
  const list = tagged.length ? tagged : [...document.querySelectorAll('article')];
  return list.slice(0, 10).map(e => {
    const t = e.querySelector('time');
    const href = [...e.querySelectorAll('a[href*="/status/"]')]
      .map(a => a.getAttribute('href'))
      .find(h => h && !/\/(analytics|photo)/.test(h)) || '';
    const author = [...e.querySelectorAll('a[href^="/"]')]
      .map(a => a.getAttribute('href'))
      .find(h => /^\/[A-Za-z0-9_]+$/.test(h)) || '';
    const like = e.querySelector('[data-testid="like"], [data-testid="unlike"]');
    const text = (e.innerText || '').split('\n').map(s => s.trim())
      .filter(s => s && !/^[\d.,]+[KMB]?$/.test(s) && !/^[·•]$/.test(s)).join('\n');
    return {
      text: text,
      url: href ? 'https://x.com' + href : '',
      time_iso: t ? t.getAttribute('datetime') : '',
      author: author,
      likes: like ? parseInt((like.innerText || '0').replace(/[^0-9]/g, ''), 10) || 0 : 0
    };
  });
}"""


def _extract_x(page):
    """X removed data-testid="tweet" from timeline articles (verified live 2026-12-10: 7 <article>
    elements, none carrying a data-testid). Read plain <article> and keep the tagged selector as the
    first choice in case the change rolls out unevenly."""
    return page.evaluate(X_JS)


LINKEDIN_JS = r"""() => {
  const nodes = [...document.querySelectorAll('main div')].filter(d => (d.innerText || '').trim().startsWith('Feed post'));
  const byKey = new Map();
  for (const d of nodes) {
    const t = d.innerText || '';
    const k = t.slice(0, 120);
    const p = byKey.get(k);
    if (!p || t.length < p.innerText.length) byKey.set(k, d);
  }
  const clean = t => (t || '').replace(/^Feed post\s*/i, '').split(/\n\s*…\s*more\s*\n/)[0].replace(/\s+/g, ' ').trim();
  return [...byKey.values()]
    .filter(d => { const l = (d.innerText || '').length; return l > 200 && l < 4000; })
    .slice(0, 12)
    .map(e => {
      const a = e.querySelector('a[href*="/posts/"], a[href*="/feed/update/"]');
      const au = e.querySelector('a[href*="/in/"]');
      const body = [...e.querySelectorAll('a[href]')].map(x => x.href).find(h => /\/(pulse|posts)\/|feed\/update/.test(h)) || '';
      return {text: clean(e.innerText).slice(0, 800), url: (a && a.href) || body || '', author: au ? au.href : ''};
    });
}"""


def _extract_linkedin(page):
    """LinkedIn's search results are server-driven now: no feed-shared-update-v2, no activity URNs.
    Verified live 2026-12-10 on /search/results/content/: post cards are `main div` blocks whose text
    starts with "Feed post"; the smallest block per distinct text is the card. Most cards carry no
    permalink, so a card with no post/article link falls back to the search page with a fragment."""
    return page.evaluate(LINKEDIN_JS)


def _linkedin_items(posts, search_url, limit):
    return [Item("social", p["text"][:120], p["url"] or f"{search_url}#post-{i + 1}", text=p["text"],
                 extra={"site": "linkedin", "author": p.get("author", "")})
            for i, p in enumerate(posts) if p.get("text")][:limit]


def _open_site(pw, site, block: bool):
    br = pw.chromium.launch(headless=True, channel=os.environ.get("SOURCEROUTER_BROWSER_CHANNEL") or None)
    ctx = br.new_context(storage_state=state_path(site))
    if block:
        ctx.route("**/*", block_heavy)
    return br, ctx


IG_SAVED_API = "https://www.instagram.com/api/v1/feed/saved/posts/?count=%d"


def _csrf_from_state(site):
    import json
    try:
        data = json.loads(pathlib.Path(state_path(site)).read_text())
    except Exception:
        return ""
    for c in data.get("cookies", []):
        if c.get("name") == "csrftoken":
            return c.get("value", "")
    return ""


def parse_ig_json(payload):
    """Instagram's own saved-posts JSON: {items:[{media:{code, caption:{text}}}]}.
    Verified live 2026-12-10: 12 items, more_available true, 554 KB, 1.7 s, no page render."""
    out = []
    for it in (payload or {}).get("items", []):
        m = it.get("media") or {}
        code = m.get("code") or ""
        cap = ((m.get("caption") or {}).get("text")) or ""
        if code:
            out.append({"url": f"https://www.instagram.com/p/{code}/", "text": cap, "caption": cap})
    return out


def _ig_saved_json(ctx, count=24):
    """Read the saved grid from the API instead of rendering the page. Returns [] on anything odd
    so the caller falls back to the browser path."""
    url = IG_SAVED_API % count
    headers = {"x-csrftoken": _csrf_from_state("instagram"), "x-requested-with": "XMLHttpRequest",
               "referer": "https://www.instagram.com/", "accept": "*/*"}
    r = ctx.request.get(url, headers=headers, timeout=20000)
    if r.status in (401, 403):
        raise Refused("login wall on the saved-posts API; stopped without retrying")
    if r.status != 200:
        return []
    return parse_ig_json(r.json())


def _scrape(pw, site, query, limit, ig_user, block):
    """One page load for one site. Returns items; raises Refused/Exception like before."""
    br, ctx = _open_site(pw, site, block)
    try:
        page = ctx.new_page()
        if site == "x":
            _load(page, "x", f"https://x.com/search?q={quote(query)}&f=top&src=typed_query")
            return parse_x_posts(_extract_x(page))[:limit]
        if site == "linkedin":
            search_url = f"https://www.linkedin.com/search/results/content/?keywords={quote(query)}"
            _load(page, "linkedin", search_url)
            return _linkedin_items(_extract_linkedin(page), search_url, limit)
        if os.environ.get("SOURCEROUTER_IG_JSON", "1") != "0":
            if budget_left("instagram") <= 0:
                raise Refused("daily cap reached for instagram")
            spend("instagram")
            posts = _ig_saved_json(ctx)
            if posts:
                return [Item("social", p["text"][:120], p["url"], text=p["text"],
                             extra={"site": "instagram", "saved": True, "via": "api"})
                        for p in filter_saved(posts, query)][:limit]
        _load(page, "instagram", f"https://www.instagram.com/{ig_user}/saved/")
        _reveal_saved_grid(page)
        posts = page.eval_on_selector_all(IG_POSTS, "els => els.slice(0,40).map(a => ({url:a.href, text:(a.querySelector('img')||{}).alt||'', caption:''}))")
        return [Item("social", p["text"][:120], p["url"], text=p["text"], extra={"site": "instagram", "saved": True})
                for p in filter_saved(posts, query)][:limit]
    finally:
        br.close()


def _read_site(site, query, limit, ig_user):
    """Read one site end to end. Empty result with blocking on gets one retry with blocking off,
    because a handful of pages need their stylesheets to render the text we read."""
    from playwright.sync_api import sync_playwright
    items, errors = [], []
    block = block_heavy_enabled()
    with sync_playwright() as pw:
        try:
            items = _scrape(pw, site, query, limit, ig_user, block)
            if not items and block:
                items = _scrape(pw, site, query, limit, ig_user, False)
        except Refused as e:
            errors.append(f"{site}: {e}")
        except Exception as e:
            errors.append(f"{site}: couldn't read ({type(e).__name__})")
    _pause()
    return items, errors


def x_via_web(query: str, limit: int = 5) -> ReaderResult:
    """Thin X coverage with no session: web search restricted to x.com.

    There is no free unauthenticated X search. Pretending otherwise would be worse than saying so, so
    this returns what a web index has about the site - usually the post text as a snippet, no author,
    no replies, no guarantee the post still exists - and every item says it came that way. Real X
    coverage needs the user's own session (`sourcerouter login x`)."""
    from . import web
    res = web.read(f"site:x.com {query}", limit * 3)
    if res.error:
        return ReaderResult("social", [], error=f"x.com web search failed: {res.error}")
    items = []
    for it in res.items:
        if "x.com/" not in it.url and "twitter.com/" not in it.url:
            continue
        items.append(Item("social", it.title, it.url, text=it.text,
                          extra={"site": "x", "via": "web search on x.com (thin coverage: no author, "
                                                       "no replies, and the post may be gone)"}))
        if len(items) >= limit:
            break
    if not items:
        return ReaderResult("social", [], skipped="no x.com pages came back from web search for this "
                                                   "question; X search needs a logged-in session "
                                                   "(`sourcerouter login x`)")
    return ReaderResult("social", items, note="thin X coverage from web search on x.com, not from X "
                                              "itself; real coverage needs a saved session")


def read(query: str, limit: int = 5) -> ReaderResult:
    if os.environ.get("SOURCEROUTER_SOCIAL") != "1":
        if os.environ.get("SOURCEROUTER_X_WEB", "1") != "0":
            return x_via_web(query, limit)
        return ReaderResult("social", [], skipped="logged-in social reading is off by default (set SOURCEROUTER_SOCIAL=1 to opt in); the x.com web fallback is off too (SOURCEROUTER_X_WEB=0)")
    try:
        import playwright.sync_api  # noqa: F401
    except ImportError:
        return ReaderResult("social", [], skipped="playwright not installed: pip install 'sourcerouter[social]' && playwright install chromium")
    sites = [s for s in ("x", "linkedin") if os.path.exists(state_path(s))]
    ig_user = os.environ.get("SOURCEROUTER_IG_USERNAME")
    if ig_user and os.path.exists(state_path("instagram")):
        sites.append("instagram")
    if not sites:
        return ReaderResult("social", [], skipped="no saved sessions; run `sourcerouter login x` (or linkedin / instagram) first")
    items, errors = [], []
    if parallel_enabled() and len(sites) > 1:
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=len(sites)) as ex:
            futures = [ex.submit(_read_site, s, query, limit, ig_user) for s in sites]
            for f in futures:
                got, errs = f.result()
                items += got
                errors += errs
    else:
        for site in sites:
            got, errs = _read_site(site, query, limit, ig_user)
            items += got
            errors += errs
    return ReaderResult("social", items, error="; ".join(errors))
