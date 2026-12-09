"""X / LinkedIn / Instagram via the USER'S OWN browser session. OFF by default.

Safety contract (enforced in code, tested):
- opt-in: SOURCEROUTER_SOCIAL=1 and a saved session file per site (Playwright storage_state JSON)
- public posts / search results only; Instagram only the user's own saved items
- never opens messaging: any URL touching DMs/inbox/messaging is refused
- human-paced (random 4-9 s between loads) and capped per day (SOURCEROUTER_SOCIAL_DAILY_CAP, default 15 page loads)
- stops immediately on login wall, checkpoint or challenge and reports "couldn't read"; never retries or tries to get past it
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


def _extract_x(page):
    return page.eval_on_selector_all('article[data-testid="tweet"]', """els => els.slice(0,10).map(e => {
      const t = e.querySelector('div[data-testid="tweetText"]');
      const tm = e.querySelector('time');
      const a = (tm && tm.closest('a')) || e.querySelector('a[href*="/status/"]');
      const u = e.querySelector('div[data-testid="User-Name"] a');
      const like = e.querySelector('[data-testid="like"], [data-testid="unlike"]');
      return {text: t ? t.innerText : '', url: a ? a.href : '', time_iso: tm ? tm.getAttribute('datetime') : '', author: u ? u.getAttribute('href') : '', likes: like ? parseInt((like.innerText||'0').replace(/[^0-9]/g,''))||0 : 0};
    })""")


def _extract_linkedin(page):
    return page.eval_on_selector_all('div.feed-shared-update-v2, li.reusable-search__result-container', """els => els.slice(0,8).map(e => {
      const a = e.querySelector('a[href*="/posts/"], a[href*="/feed/update/"]');
      return {text: e.innerText.slice(0,800), url: a ? a.href : '', time_iso:'', author:'', likes:0};
    })""")


def read(query: str, limit: int = 5) -> ReaderResult:
    if os.environ.get("SOURCEROUTER_SOCIAL") != "1":
        return ReaderResult("social", [], skipped="logged-in social reading is off by default (set SOURCEROUTER_SOCIAL=1 to opt in)")
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return ReaderResult("social", [], skipped="playwright not installed: pip install 'sourcerouter[social]' && playwright install chromium")
    sites = [s for s in ("x", "linkedin") if os.path.exists(state_path(s))]
    ig_user = os.environ.get("SOURCEROUTER_IG_USERNAME")
    if ig_user and os.path.exists(state_path("instagram")):
        sites.append("instagram")
    if not sites:
        return ReaderResult("social", [], skipped="no saved sessions; run `sourcerouter login x` (or linkedin / instagram) first")
    items, errors = [], []
    with sync_playwright() as pw:
        for site in sites:
            try:
                br = pw.chromium.launch(headless=True, channel=os.environ.get("SOURCEROUTER_BROWSER_CHANNEL") or None)
                ctx = br.new_context(storage_state=state_path(site))
                page = ctx.new_page()
                if site == "x":
                    _load(page, "x", f"https://x.com/search?q={quote(query)}&f=top&src=typed_query")
                    items += parse_x_posts(_extract_x(page))[:limit]
                elif site == "linkedin":
                    _load(page, "linkedin", f"https://www.linkedin.com/search/results/content/?keywords={quote(query)}")
                    items += [Item("social", p["text"][:120].replace("\n", " "), p["url"], text=p["text"], extra={"site": "linkedin"})
                              for p in _extract_linkedin(page) if p["url"]][:limit]
                else:
                    _load(page, "instagram", f"https://www.instagram.com/{ig_user}/saved/")
                    posts = page.eval_on_selector_all('a[href*="/p/"], a[href*="/reel/"]', "els => els.slice(0,40).map(a => ({url:a.href, text:(a.querySelector('img')||{}).alt||'', caption:''}))")
                    items += [Item("social", p["text"][:120], p["url"], text=p["text"], extra={"site": "instagram", "saved": True})
                              for p in filter_saved(posts, query)][:limit]
                br.close()
            except Refused as e:
                errors.append(f"{site}: {e}")
            except Exception as e:
                errors.append(f"{site}: couldn't read ({type(e).__name__})")
            _pause()
    return ReaderResult("social", items, error="; ".join(errors))
