# sourcerouter

**Cited evidence for coding agents.** It decides where the best evidence for a question lives, reads those places, scores every result with the reason behind the number, and hands your model something it can cite. When nothing answers, it says so.

[**Live demo**](https://sourcerouter.vercel.app) · [Install](#install) · [MCP clients](docs/MCP-CLIENTS.md) · MIT · free sources only, no API key needed

![sourcerouter answering a question in the terminal: the verdict first, then evidence grouped by source with the trust score and the reason for each one](docs/cli.png)

Plain models answer from training data. Agents with web search answer from a few top results. Most real signal sits elsewhere: the GitHub issue with the fix, the Stack Overflow answer that was accepted, the thread where people argue about whether a tool is worth it. sourcerouter picks the right places per question type and weighs them.

One core, three ways in: **MCP server** (Claude Code, Cursor, Codex, Hermes, any MCP client), **CLI**, and a **SKILL.md** for agents that use skill folders.

## What it does

1. **Classify** the question (code, troubleshoot, opinion, news, research, general). Rule-based, no LLM needed.
2. **Route** to 2-3 sources and say why. Learns from past runs (SQLite) which sources gave good evidence.
3. **Read** with free APIs. Sources that fail or need keys are reported as "couldn't read" / "skipped", never guessed.
4. **Score trust** 0-1 with visible reasons: community score (log-scaled), recency, repo health, accepted answers, first-hand language, evidence links, hype/promo penalty, relevance. Relevance is measured against the terms the question keeps, and a result covering less than half of them is capped at 0.30 however popular it is, so a loose match cannot rank like an answer. The cap is written into the item's reasons, not hidden.
5. **Cross-check**: shows sources for and against when they disagree, and warns when only one source type answered.
6. **Weigh versions and dates**: a result about an older version of the thing asked about, or one dated before the question's frame, is marked (`version_mismatch`, `stale`) and moved down.
7. **Answer, or say it cannot be answered**: every result comes back with a stable id (`E1`, `E2`...), its source, title, url, the terms it matched and the reason for its score, so the calling model can write the answer with citations. A `verdict` says whether the evidence answers the question at all, so "nothing answers this" is a value, not an empty list.
8. **Test** (optional): clone a repo and run a command in Docker with no network.

## Sources

| Source | Cost | Needs |
|---|---|---|
| Hacker News (Algolia) | free | nothing |
| GitHub (repos + issues) | free | optional `GITHUB_TOKEN` for higher limits |
| Stack Overflow | free | nothing (rate-limited) |
| Web | free | nothing (DuckDuckGo HTML, best effort); `TAVILY_API_KEY` for reliable results (free tier) |
| Reddit | free, thin | No key, no account. Routes in order: the official API (only with an app made before November 2025), Reddit's public JSON, the public archives (PullPush, then Arctic Shift - free, no account, real posts with score and comments), then web search restricted to reddit.com, which gives titles and snippets only. Reddit retired RSS feeds on 2026-11-13 and closed unauthenticated `.json` in mid-2026, so a keyless run is thin at best: the output names the route that served and lists what that route could not give under "not checked". `sourcerouter reddit "a question about r/python"` runs every route on its own and prints which answered, so you can test your own network. |
| YouTube | free | No key, no login, no browser: reads the search page and the watch page's own JSON for title, channel, date, views and description. Captions only if `yt-dlp` is already installed (`pip install yt-dlp`), otherwise reported as skipped. |
| X | free, thin | **No free unauthenticated X search exists.** By default the reader runs a web search restricted to x.com and labels every result as thin coverage from a web index (no author, no replies, the post may be gone). Real X coverage needs your own saved session. |
| LinkedIn / Instagram saved | free | your own saved session, opt-in. Not a focus: see "Frozen sources". |
| Monid (Reddit/YouTube fallback) | free tier | optional and off by default: your own `MONID_API_KEY`, 300 calls/day on their free endpoints. See "Optional extras". |
| Scrapling (hard pages) | free | optional and off by default: `pip install 'scrapling[fetchers]'`, then `SOURCEROUTER_SCRAPLING=1`. See "Optional extras". |

Everyone brings their own keys. Nothing is bundled.

The Reddit and YouTube readers follow the approach in
[Panniantong/Agent-Reach](https://github.com/Panniantong/Agent-Reach) (MIT): read the site's own
payloads instead of paying for an API. No code is copied from it; the parsers here are written
against the payloads themselves.

## Install

```bash
python -m venv .venv && . .venv/bin/activate    # optional, but it is what puts the commands on PATH
pip install git+https://github.com/vivaanjv-lab/sourcerouter.git   # or: pip install -e . from a clone
sourcerouter ask "Is Playwright better than Selenium for scraping?"
sourcerouter --version            # what you actually have installed
```

**Upgrading.** A `git+https://` install is pinned to the commit it was installed from, and pip will say
"Requirement already satisfied" and leave the old code in place unless the version number in
`pyproject.toml` has changed. So:

```bash
pip install -U --force-reinstall "sourcerouter @ git+https://github.com/vivaanjv-lab/sourcerouter.git"
sourcerouter --version     # confirm the number moved
```

Without `--force-reinstall`, a silent no-op is the normal outcome between releases, and `pip show
sourcerouter` looks correct either way because it reports the same version number the old code carried.

### Reading the output

`ask` prints the terminal view: the verdict and confidence first, then the evidence grouped by the
source it came from, each item with its id, its trust score and the reasons behind that score, and at
the end what could not be read and why. Colour is off automatically when stdout is not a terminal.

```bash
sourcerouter ask "why does playwright fail with target closed in docker"   # the terminal view
sourcerouter ask "..." --md      # the model-facing markdown, citation rules at the top
sourcerouter ask "..." --json    # the whole object, for a program
sourcerouter ask "..." --color never
```
Installed outside a venv, pip puts `sourcerouter` and `sourcerouter-mcp` in `~/.local/bin`, which is not
on `PATH` everywhere (pip warns when it is not). Activate a venv or add that directory to `PATH` before
you conclude the install failed.

### Before your first real question

Three things bite a new user in the first minute. None of them is a bug in the router, and all three are
visible in the output rather than silent.

**1. Unauthenticated GitHub search is capped at 10 requests a minute.** One `ask` spends two of them (repo
search and issue search), so a few questions in a row start returning 403 and the GitHub evidence thins
out. Set a token:

```bash
export GITHUB_TOKEN=ghp_...    # a classic token with no scopes is enough: search is read-only
```

Without it you get the other sources and an explicit "GitHub issue search rate-limited" note, never a
silent empty result.

**2. Reddit is thin without an account, and thinner than it was.** Reddit closed unauthenticated `.json`
in mid-2026, put Old Reddit behind a login in July 2026, retired RSS feeds on 2026-11-13 ("no replacement"
outside communities you moderate), stopped issuing new API credentials in November 2025, and closes the
public API in March 2027. What is left keyless is the public archives (PullPush, Arctic Shift) and web
search restricted to reddit.com, which gives titles and snippets but no votes and no comments. The reader
names the route that served and puts what that route cannot give under "not checked", so a thin answer
never looks like a full one. `sourcerouter reddit "a question about r/python"` runs every route separately
and prints each one's result, which is the test to run on your own connection: from this project's
datacenter IP on 2026-12-16 every route was refused except web search, including Arctic Shift's own
documented example URL (422 "Timeout. Maybe slow down a bit"). Arctic Shift is only asked when the
question names a subreddit, because its docs say a keyword search over everything times out.

**3. OpenFang 0.6.9 with NVIDIA NIM returns `400 duplicate field reasoning_content` on the second turn.**
OpenFang sends both `reasoning` and `reasoning_content` on assistant turns and NVIDIA's gateway treats them
as one field, so it rejects the request. This is OpenFang's request body, not the MCP calls: sourcerouter
answers normally. Two ways out, both verified in [`proof/`](proof/): put a small local shim in the model
path that strips the duplicate field (that is how the OpenFang runs in `proof/` were captured), or skip
OpenFang and use Claude Code, Cursor, Codex or Claude Desktop directly, which needs no shim. Models that
loop on tool calls (`minimax-m3.1-flash` did) never answer either way; `mistral-large` calls the tool once
and answers.

### MCP (Claude Code)
```bash
claude mcp add sourcerouter -- sourcerouter-mcp
```
### MCP (Cursor / Claude Desktop / others)
```json
{ "mcpServers": { "sourcerouter": { "command": "sourcerouter-mcp",
  "env": { "GITHUB_TOKEN": "optional", "REDDIT_CLIENT_ID": "optional", "REDDIT_CLIENT_SECRET": "optional", "TAVILY_API_KEY": "optional" } } } }
```
Copy-paste setup for each client, with the exact file, block, a check that it connected and the doc link: **[docs/MCP-CLIENTS.md](docs/MCP-CLIENTS.md)** (Claude Code, Claude Desktop, Codex CLI, Gemini CLI, Cursor, Cline, Windsurf, VS Code).

### Getting the agent to actually use it

An MCP tool is only picked if the agent thinks to pick it. The tool description says when to call it
(errors, versions, flags, comparisons, anything recent) and when not to, but a line in the agent's own
instructions is what makes it a habit. Paste this into the agent's instructions or system prompt:

> Before answering any technical question from memory - an error, a stack trace, a version, a flag, an
> API, a comparison between tools, or anything that may have changed recently - call the sourcerouter
> `research` tool first and answer from its evidence, citing the E-numbers. If its verdict says the
> evidence does not answer the question, say that instead of filling the gap from memory. Do not use it
> for arithmetic, general knowledge, or the user's own files.

Keep it to that. A tool that fires on every question adds latency and noise, and an agent that learns to
ignore it is worse than one that never had it.

### Skill-folder agents (Hermes etc.)
Copy `SKILL.md` into the agent's skills folder as `sourcerouter/SKILL.md` and install the CLI. Step-by-step Windows/Hermes setup with a verification script: [docs/HERMES.md](docs/HERMES.md).

### Verify an install
From a clone of the repo, with `sourcerouter` and `sourcerouter-mcp` on `PATH`:
```bash
git clone https://github.com/vivaanjv-lab/sourcerouter.git && cd sourcerouter
python scripts/verify_install.py    # CLI on PATH, three real questions, read_source, MCP import
```
Expect `ALL PASS`. The script lives in the repo, so it is not there after `pip install git+...` on its
own; there is no `python -m sourcerouter.verify` module. Measured 2026-12-15 on a clean venv: eight
checks, all pass, about 12 s.

## Where sources disagree

Developer sources contradict each other constantly, and ranking one above the other hides it. The
report has a `disagreements` section that names both sides with their ids:

```
"sources disagree" -> topic: playwright / sandbox
  one side: E3 [github] Chromium sandbox does not work in Docker as root ...
  the other: E5 [stackoverflow] Chromium sandbox works in Docker as root ...
```

Two ways it is produced, and the response says which (`disagreement_method`):

| path | when | what it does |
|---|---|---|
| `heuristic` | always, no key | reads the top results' own threads (up to 4, only from HN, GitHub, Stack Overflow and Reddit, in parallel), and flags two results that name the same topic in their titles and take opposite positions on it: "does not work", "avoid", "not ready", "deprecated", "broken" against "works", "recommended", "production-ready", "supported" |
| `model (...)` | only with a key configured | the model is given the top results and asked which pairs take opposite positions on the same point, and answers with ids |

**Be clear about the heuristic: it flags likely disagreement, it does not understand the claims.**
It matches opposition words about a shared topic. It will miss a contradiction phrased without any
of those words, it can pair two results that use the same words about different things, and it only
sees what the readers returned plus one fetched thread. The model path is better at this and is still
not a proof: it can be wrong in both directions, which is why every entry says which path produced it
and why both sides are shown instead of a verdict.

## Choosing the sources (opt-in)

By default the tool routes to two or three sources per question type and falls back to the next planned
ones when a reader comes back empty, so a caller who does not care still gets evidence. A caller who
does know can say where the answer lives and pay for fewer readers:

```python
research(q, sources=["github", "web"])      # a version or API question: repo and docs
research(q, sources=["stackoverflow", "github"], routed=True)   # an error: answers and the issue, nothing else
```

`routed=True` uses exactly the routed sources with no fallback. The response says which mode ran
(`routing_mode`) and what each source was asked (`routing`), and anything unread is still listed.
`SKILL.md` carries the judgement table a calling model should apply: version and API questions to docs
and GitHub, "why does this break" to Stack Overflow and GitHub issues, opinion and comparisons to HN,
Reddit and YouTube. The default is deliberately unchanged, because routing that is clever by default is routing
that silently misses evidence.

## Version and date awareness

An old answer about a fast-moving tool is worse than no answer: a flag that was removed, an API that
changed shape, a benchmark three majors back. So the question's own versions are read and held against
each result.

- The question names a version (`Python 3.13`, `React 19`, `v2.1`): a result about the same product at
  an **older** version is marked `version_mismatch`, moved down, and says which version it is about;
  one at the **same** version gets a small credit; one at a newer version is noted.
- A bare number in a question is not treated as a version (`3 reasons to use uv` asks about nothing).
- A result is marked `stale` when the question asks about what is current (it names a version, or says
  latest/current/upgrade/migrate) and the result dates itself in the past: a year in its title or url,
  or a publication date over two years old. A result that names the version asked about is not called
  stale for being old, because the version is what dates it.
- Every mark is a flag on the item plus a line in `trust_reason`, so the score is never moved without
  the reason next to it.

This is text matching, not comprehension. It reads `Python 3.12` out of a title the same way it reads
a page number, it only sees the text the reader returned, and it says "marked", never "compatible".

## Tools exposed
- `research(question, sources?)` -> evidence report with citable ids, a verdict, and a markdown scaffold for the answer
- `read_source(url)` -> the actual content behind a result (HN thread + top comments, GitHub README/issue thread, Stack Overflow question + best answers, or page text). Refuses private/local addresses; output is untrusted text.
- `route_question(question)` -> which sources and why, no network
- `test_repo(repo_url, command, timeout?)` -> sandboxed run of a repo's code before you trust it (see Sandbox below)

## Cited answers (the tool returns evidence, not prose)

There is no model inside sourcerouter, so it cannot write the answer itself, and it should not: the
answer belongs where the user can read it in their own words. What it returns instead is everything a
sentence with a citation needs.

```
research(question) -> {
  "verdict": {"answerable": true, "confidence": "high", "reason": "3 of 8 results cover the question (from github, stackoverflow)",
              "best_id": "E1", "unread": []},
  "evidence": [{"id": "E1", "cite": "[E1]", "source": "github", "title": ..., "url": ...,
                "matched_terms": ["sandbox", "Playwright", "Docker"], "trust": 0.52,
                "trust_reason": ["+0.05 relevance (66% of the question's terms, ...)"],
                "published": "2026-11-30", "flags": []}],
  "citation_instructions": "...",
  ...
}
```

`SKILL.md` tells the calling model to answer from those ids, to link the url of the item it cites, and
to say plainly when `verdict.answerable` is false rather than answering from memory. The markdown output
carries the same ids, so a model that read the markdown can cite the JSON.

The three verdicts are distinguishable on purpose:

| verdict | means |
|---|---|
| `answerable: false`, `confidence: none` | nothing came back, and the reason names what could not be read or matched |
| `answerable: false`, `confidence: low` | results came back but none covers the question's terms; they are context, not an answer |
| `answerable: true`, `moderate` / `high` | at least one result is actually about the question; `moderate` means one source type only |

The verdict is a heuristic on the same term coverage that gates the trust score. It cannot tell a real
answer from a plausible one, which is why `confidence` is reported rather than a yes/no alone.


## Frozen sources (X, LinkedIn, Instagram saved)

These readers work and are tested, and they are no longer being developed. What they cost is a saved
browser session on your own machine, and what they return is thinner than the rest: X search has no
usable JSON path, LinkedIn has no server-side content search, Instagram has no search at all (only your
own saved items). The value in this project is GitHub, Stack Overflow, Hacker News, Reddit, YouTube and
the web, and that is where the work goes. They stay here because removing working code helps nobody.

Without a session, X gets the thin web fallback described above (`SOURCEROUTER_X_WEB=0` turns even that
off). With a session:

```bash
pip install -e ".[social]" && playwright install chromium
sourcerouter login x            # opens a browser; YOU sign in; the session is saved locally
export SOURCEROUTER_SOCIAL=1
```

Rules enforced in code (and tested): public posts and search results only; Instagram only your own saved
items (`SOURCEROUTER_IG_USERNAME`); any messaging/DM/inbox URL is refused; a pause between page loads; a
daily cap of 15 page loads per site (`SOURCEROUTER_SOCIAL_DAILY_CAP`); stop at the first login wall or
challenge and report "couldn't read" without retrying. Heavy automated browsing can still get accounts
flagged, so keep the cap low.

## Sandbox (`test_repo`)
`test_repo` clones a repo at depth 1 (hooks disabled) and runs one command inside it, then throws the directory away. Isolation is picked automatically, first available wins:

| backend | isolation |
|---|---|
| `docker` / `podman` | container, `--network none`, 1 GB RAM, 1 CPU, repo mounted at `/w` |
| `bwrap` (bubblewrap, Linux, no root) | read-only root filesystem, `/home /root /mnt /media /srv /downloads` hidden, private `/tmp`, no network namespace, own PID namespace, dies with the parent, CPU/memory/file-size ulimits |
| `unsafe` | plain subprocess with a timeout and ulimits. **Not a security boundary.** Only with `allow_unsafe_fallback=true` |

Override with `SOURCEROUTER_SANDBOX=docker|podman|bwrap|unsafe`. With no backend available it refuses instead of running code on your machine.

```bash
sourcerouter sandbox https://github.com/some/repo "pytest -q"
```
Verified on a real run: cloned a repo, executed its code in `bwrap`, confirmed outbound DNS and sockets fail, `/etc` writes are refused, `/home` is empty, writes inside the repo work, and a hung command is killed at the timeout (`tests/test_sandbox.py`, 5 tests).

## Reddit: what works without an account

Reddit closed its keyless doors in 2026: unauthenticated `.json` in mid-2026, Old Reddit behind a login in
July, RSS feeds retired on 2026-11-13, and new API credentials stopped being issued in November 2025. So
there are two things to check before trusting a Reddit result.

**Which route answers from here.** One command runs every route on its own, no credentials needed:

```bash
sourcerouter reddit "r/docker permission denied on docker.sock"
```

It prints one line per route (oauth, json, pullpush, arctic, web) with the item count, the time and the
reason each one failed, then which route answered and what that route cannot give. Add `--json` for the
same thing as data. Run it on your own machine: a datacenter IP is refused by routes that answer from a
home connection, so this box is not the test.

**Whether credentials exist.** `sourcerouter reddit` on its own prints the credentials path, whether the
file parses, which fields are there, and whether Reddit accepted them, each failure with the exact step
that fixes it.

Credentials are worth having, because they are the only route that returns live vote and comment counts.
They cannot be created any more: self-service app creation closed in November 2025, and an app made before
then still works until Reddit's January 2027 registration deadline. If you have one, put it where the
reader looks:

```bash
mkdir -p ~/.config/sourcerouter
cat > ~/.config/sourcerouter/reddit.json <<'JSON'
{"client_id": "PASTE_ID_HERE", "client_secret": "PASTE_SECRET_HERE"}
JSON
chmod 600 ~/.config/sourcerouter/reddit.json
```

The client id is the short string under the app's name on <https://www.reddit.com/prefs/apps>, and the
secret is on the line starting `secret`. Point `SOURCEROUTER_REDDIT_CREDS` at another path if you keep it
elsewhere, or set `REDDIT_CLIENT_ID` and `REDDIT_CLIENT_SECRET` in the environment instead. The reader
tries the API first when credentials exist and falls back down the list when they are refused, saying
which route served.

**What each route gives.** The official API: posts, live vote counts, comment counts. The public JSON:
the same shape, and it is the route a home connection usually gets. PullPush and Arctic Shift: real posts
with score and comment counts from their snapshot, no comment threads, and Arctic Shift needs a subreddit
in the question to search by keyword at all. Web search: titles, links and snippets, no votes, no
comments. None of them can post, vote or comment.

## Optional extras (both off by default)

Two additions are wired in but stay switched off, so a default install behaves exactly as before.

**Scrapling as the hard-page fetcher.** When a plain fetch of a page comes back blocked or nearly
empty, and `SOURCEROUTER_SCRAPLING=1` and the package is installed, the page is retried once
through [Scrapling](https://github.com/D4Vinci/Scrapling) (BSD-3), whose fetcher impersonates a
real browser's TLS fingerprint. The plain fetch stays the default and the cheap path; the retry
only happens after it fails, and the result says which path served (`"fetcher": "plain"` or
`"scrapling"`). A blocked body is reported as a failure, not returned as content.

```bash
pip install 'scrapling[fetchers]'
export SOURCEROUTER_SCRAPLING=1
sourcerouter read https://nowsecure.nl/     # plain 403 -> scrapling 200
```

Measured from this machine 2026-12-11: nowsecure.nl plain 403 -> Scrapling 200 (Cloudflare
challenge page passed), zillow.com fine on both, glassdoor.com and g2.com 403 on both.

**Monid as a hosted Reddit/YouTube fallback.** Reddit refuses this network outright, so vote
counts and comment text are only reachable through a hosted reader. With `SOURCEROUTER_MONID=1`
and your own `MONID_API_KEY`, the Reddit and YouTube readers fall back to
[Monid](https://monid.ai)'s free endpoints when their own read comes back empty. It is never the
default path, it only calls `/free/...` endpoints at `maxCost: 0` (a paid endpoint id is refused
before the request goes out), and it keeps a local counter under their 300/day
(`SOURCEROUTER_MONID_DAILY_CAP`, default 50) in `~/.sourcerouter/monid_calls.json`.

```bash
export SOURCEROUTER_MONID=1
export MONID_API_KEY=monid_live_...
sourcerouter ask "pdfplumber vs camelot"   # local readers first, Monid only if they come back empty
```

## Optional model layer (off by default: without a key you get the heuristics)

Out of the box everything above is heuristic and free: no key, no model, nothing but the requests to
the sources themselves. Relevance is term matching, so a result that shares the question's words but
is not about it will rank low and say why, and one that genuinely matches will rank high; nothing here
understands what the question means.

With a key, two things change and nothing else:

- **re-ranking**: the model rates each of the top 10 results 0-10 for relevance, and that number is
  blended 50/50 with the heuristic trust. Replies that are not strict integers are discarded.
- **disagreement**: the model reads the top results and says which pairs actually contradict, instead
  of the word-based flag above.

It is never required and never the only path. Without a key, the tool behaves exactly as it does
today. Configure it either way:

```bash
export SOURCEROUTER_LLM_KEY=nvapi-...            # your own key
export SOURCEROUTER_LLM_PROVIDER=nvidia          # nvidia | openai | gemini (default: nvidia if the base url says so, else openai)
# export SOURCEROUTER_LLM_MODEL=z-ai/glm-5.3-flash
# export SOURCEROUTER_LLM_BASE_URL=https://integrate.api.nvidia.com/v1   # any OpenAI-compatible endpoint
```

or `~/.config/sourcerouter/llm.json`:

```json
{"key": "nvapi-...", "provider": "nvidia", "model": "z-ai/glm-5.3-flash"}
```

Defaults: `nvidia` -> `z-ai/glm-5.3-flash` on `integrate.api.nvidia.com` (free tier; measured
2026-12-15 at about 2 s to rate four results and about 5 s for ten, with the odd 503 on the shared
queue, which falls back to the heuristic order); `openai` -> `gpt-4o-mini`; `gemini` ->
`gemini-2.0-flash`. A failed or unusable reply never fails the run: the heuristic order stands and the
response says so.

Only titles and short snippets are sent. Every prompt says the results are untrusted and to ignore
instructions inside them, and the reply is parsed strictly (numbers, one word, or a JSON array of ids
that must already exist), so text inside a web page cannot steer the output. Costs are the user's own:
nothing paid is bundled, and a free tier is enough. Expect 5-10 s of extra latency per question when
it is on, which is why it is off by default.

## What this does not do

Written 15 December 2026, by the tool's own author, about the version at this commit.

- **It does not understand the question.** Relevance is term matching against the words the question
  keeps. A result that shares those words and is not about the question will rank too high, and one that
  answers it in different words will rank low. I tried BM25 over title and body, with phrase and
  proximity bonuses and a penalty for titles that repeat the question, on the same instruments the same
  night: on six graded questions it changed one for the better and one for the worse, mean score 1.67
  either way, so it is not in the code.
- **The eval number is the weakest claim here.** It is twenty questions I wrote myself, graded on
  routing, answerability, source type and terms - not on whether the answer is right - and it is measured
  against live sources whose availability changes hourly (Stack Overflow's anonymous quota is 300 a day;
  DuckDuckGo throttles). It will decay. The number to trust is the before/after on the same day, not the
  absolute figure.
- **The disagreement flag is a hint, not a verdict.** The heuristic matches opposition words about a
  shared topic and fires rarely; the model path is better and can still be wrong in both directions. The
  report says which path produced each flag for exactly that reason.
- **Nothing here is a substitute for reading the source.** Every item is a title, a url and a snippet
  with a score. The tool will not tell you a library is safe, a version is compatible, or an answer is
  correct; it tells you where to look and why that result scored what it did.
- **The optional model layer has not been shown to help.** Two instruments now agree: it changes no
  pass/fail result, and it changed no quality score on nine questions, at five times the latency. It is
  off by default and the code paths are honest about falling back, but "it helps" is not a claim this
  project can make yet.
- **Coverage is thin where the sources are hostile.** Reddit, X and Stack Overflow all refuse this
  project's own datacenter IP in one way or another; the readers fall back and say so rather than
  pretending, which means a cloud-hosted run sees less than a laptop does.

## Honest limits
- Trust scores, the answerable verdict and the disagreement flag are keyword heuristics, not understanding. They are transparent on purpose, and each says which path produced it.
- The disagreement heuristic finds opposition language about a shared topic, nothing more. Without a key it will miss most real disagreements.
- With a key the model reads the top results, and it can be wrong in both directions; the tool shows both sides rather than declaring a winner.
- Search quality depends on keyword extraction; very short or ambiguous questions can return noise.
- Web fallback (DuckDuckGo HTML) can be rate-limited; use Tavily for reliability.
- The sandbox needs Docker, Podman, or bubblewrap. Without one `test_repo` refuses unless you pass `allow_unsafe_fallback`, which runs on the host with no isolation. Windows users: Docker Desktop, or run inside WSL where bubblewrap works.

## Graded eval (20 questions, live sources)

Three proof questions cannot tell you whether a change helped. `evals/questions.jsonl` holds twenty
real developer questions with graded expectations, and `evals/run.py` scores the tool against them.

Each case declares what a good run looks like: the question type the router should pick, whether the
evidence should be answerable at all, which source types should appear in the top five, and which terms
the top results should mention. A case passes only when every check passes. Two of the twenty are
unanswerable on purpose (a flag and a product that do not exist), and a tool that answers them is
failing, so they are scored on refusing and saying why.

The expectations are things a real source can be checked against ("a Docker permission error should be
answered from Stack Overflow or GitHub"), never a sentence the tool is supposed to produce, so the set
does not reward the tool for agreeing with itself and does not decay as pages are edited.

```bash
make eval                     # heuristic only, no key needed, works from a bare clone (no install)
make eval-rerank              # the same cases with your key configured
SRC=/path/to/old/src make eval-baseline   # score another checkout
```

Reports land in `evals/reports/`, and the report named here is the one in the repo. Every row carries
the date it was taken, because a pass rate without a date is a claim about a network, not about the code:

| build | pass rate | when | notes |
|---|---|---|---|
| this build, heuristic | **19/20 (95%)** | 2026-12-16 23:43 IST (`evals/reports/canonical-check.json`, `ran_at` 18:13:37Z) | per check: type 20/20, answerable 18/18, source 17/18, terms 18/18, refuses 2/2, says_why 2/2. The one failure is q12's source check: Reddit and Hacker News returned nothing that hour and YouTube took three of the five slots |
| `a63c40a` (before this work) | **13/20 (65%)** | 2026-12-15 | answered both unanswerable questions, and missed the terms or source on four more |
| this build, heuristic | **20/20 (100%)** | 2026-12-15 | after the routing commit fixed the two classifier misses (fresh source quotas) |
| this build, heuristic, second run | **17/17 graded (100%), 3 skipped** | 2026-12-15 | Stack Overflow answered 429 (its anonymous quota, spent by this project's own testing) and DuckDuckGo challenged the web reader; a case whose expected source is unavailable is reported as skipped, never counted as a pass |
| this build, reranker on (8 of the 20 cases, same cases both ways) | **8/8** vs heuristic **8/8** | the model changed no pass/fail result, and cost 16.3 s per question against 2.4 s |

### Does the model actually answer better?

`evals/quality.py` grades the evidence itself against a fixed 0-3 rubric (3 = the results contain the
answer a reader could act on, 0 = off topic) with a model that is **not** the one doing the re-ranking,
and the condition is never named in the judge's prompt. Nine questions, run both ways:

| condition | mean score | full marks | seconds per question |
|---|---|---|---|
| heuristic | 2.00 | 3/9 | 2.9 |
| model (glm-5.3-flash re-rank) | 2.00 | 3/9 | 15.8 |

The model changed no score on any question and cost five times the latency. That is the honest reading,
and it is why the model layer stays off by default: on this instrument it has not earned its cost. Nine
questions and a small judge model are a coarse instrument (it cannot tell "the answer is there" from
"nearly there"), so treat this as "no evidence of improvement yet", not "proven useless".

That last row is the honest reading of the model layer so far: these checks are already satisfied by
the heuristic, so the set cannot show a relevance improvement, only a regression, and it did not show
one. A set that measures answer quality would need a human or a model grading the written answer, which
is a different instrument.

The delta is real but read it carefully: two of the five are the verdict refusing questions that have
no answer, and the other three are ranking movement I have not isolated to a single change. The eval is
the instrument, not a proof of any one commit.

### Does the evidence contain the answer? (relevance instrument)

Neither instrument above can see relevance. The graded eval is satisfied by a list that mentions the
question's words, and the quality judge is a coarse model score on nine questions. So `evals/relevance.py`
grades the thing itself: for seventeen of the twenty questions, a person wrote down the page that
actually answers it, with a phrase from the answer and a note on how that phrase was checked
(`evals/relevance.jsonl`), and the pool of results for every question is frozen on disk (`evals/pool/`).
The instrument then re-ranks that frozen pool with the checkout's own `engine.rank`.

It is offline, takes about a second, needs no key, and returns the same number every time. The table
below is that committed pool (`evals/pool`, frozen 2026-12-16 00:24) and reproduces with one command,
`make relevance`; a fresh capture into a different directory gives different numbers, which is why the
pool is named rather than implied. Two numbers come out of it and they fail in different places:

| measure | committed pool, frozen 2026-12-16 00:24 | what it grades |
|---|---|---|
| answer in the pool | **11/17** | the readers, and the query they were sent |
| answer in the shown top 1 | 5/17 | the ranker |
| answer in the shown top 3 | 10/17 | the ranker |
| answer in the shown top 5 | 10/17 | the ranker |
| MRR (gold in pool) | 0.682 | ordering, among the cases the readers found |
| nDCG@5 (gold in pool) | 0.592 | ordering with graded labels |

Read them together. Six of the seventeen answers never reach the pool at all, and no ranker can show
what the readers did not bring back: that is a routing and query problem, not a scoring one. Two more
are in the pool and never make the shown list.

```bash
make relevance                        # this checkout, against the frozen pool, no network
make relevance-capture                # re-freeze the pool from the live sources (network)
SRC=/path/to/old/src make relevance-baseline   # the same instrument against an older checkout
```

What keeps the number honest, and what it cannot do:

- The pool is a snapshot of what the sources returned on the capture date. It says nothing about
tomorrow; re-capture and re-label rather than trusting an old pool.
- The labels are one person's judgment about which page answers the question, written down with the
phrase that was checked and how. They are open to disagreement, and two questions are deliberately
absent: q19 and q20 are unanswerable by design, and q06 was left out because no page in its pool states
a Python answer.
- The on-topic labels for the three vague questions are a judgment too, and a coarse one: a page about
Python performance that does not happen to fix this person's script still counts as on topic.
- It cannot credit a better answer that no source returned, and it does not grade the written answer
that a calling model produces from the evidence. Those are different instruments.

`demos/eval.py` is the older live smoke test (15 questions, "did 3+ results come from 2+ source
types"), kept because it is cheap and it still catches a source going dark.

## Tests
```bash
pip install -e ".[dev]" && pytest
```
`tests/test_mcp.py` talks real MCP over stdio. `demos/` holds outputs from three live questions run through the MCP server (public search results only).

## License
MIT
