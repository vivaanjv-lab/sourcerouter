# Upgrading, optional extras, known issues

## Upgrading

A `git+https://` install is pinned to the commit it was installed from, and pip will say
"Requirement already satisfied" and leave the old code in place unless the version number in
`pyproject.toml` has changed. So:

```bash
pip install -U --force-reinstall "sourcerouter @ git+https://github.com/vivaanjv-lab/sourcerouter.git"
sourcerouter --version     # confirm the number moved
```

Without `--force-reinstall`, a silent no-op is the normal outcome between releases, and `pip show
sourcerouter` looks correct either way because it reports the same version number the old code carried.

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

## Known issue: OpenFang with NVIDIA NIM

**OpenFang0.6.9 with NVIDIA NIM returns `400 duplicate field reasoning_content` on the second turn.**
OpenFang sends both `reasoning` and `reasoning_content` on assistant turns and NVIDIA's gateway treats them
as one field, so it rejects the request. This is OpenFang's request body, not the MCP calls: sourcerouter
answers normally. Two ways out, both verified in [`proof/`](proof/): put a small local shim in the model
path that strips the duplicate field (that is how the OpenFang runs in `proof/` were captured), or skip
OpenFang and use Claude Code, Cursor, Codex or Claude Desktop directly, which needs no shim. Models that
loop on tool calls (`minimax-m3.1-flash` did) never answer either way; `mistral-large` calls the tool once
and answers.
