# sourcerouter

An agent tool that decides **where the best evidence lives for a question**, reads those places, scores how much to trust each result (with reasons), shows where sources disagree, and can test found code in a sandbox before recommending it.

Plain models answer from training data. Agents with web search answer from a few top results. Most real signal sits elsewhere: the GitHub issue with the fix, the Stack Overflow answer that was accepted, the thread where people argue about whether a tool is worth it. sourcerouter picks the right places per question type and weighs them.

One core, three ways in: **MCP server** (Claude Code, Cursor, Codex, Hermes, any MCP client), **CLI**, and a **SKILL.md** for agents that use skill folders.

## What it does

1. **Classify** the question (code, troubleshoot, opinion, news, research, general). Rule-based, no LLM needed.
2. **Route** to 2-3 sources and say why. Learns from past runs (SQLite) which sources gave good evidence.
3. **Read** with free APIs. Sources that fail or need keys are reported as "couldn't read" / "skipped", never guessed.
4. **Score trust** 0-1 with visible reasons: community score (log-scaled), recency, repo health, accepted answers, first-hand language, evidence links, hype/promo penalty, relevance.
5. **Cross-check**: shows sources for and against when they disagree, and warns when only one source type answered.
6. **Test** (optional): clone a repo and run a command in Docker with no network.

## Sources (v0.1)

| Source | Cost | Needs |
|---|---|---|
| Hacker News (Algolia) | free | nothing |
| GitHub (repos + issues) | free | optional `GITHUB_TOKEN` for higher limits |
| Stack Overflow | free | nothing (rate-limited) |
| Web | free | nothing (DuckDuckGo HTML, best effort); `TAVILY_API_KEY` for reliable results (free tier) |
| Reddit | free | Works without keys via web search restricted to reddit.com threads (titles, links, snippets; no vote counts or comment text). With `REDDIT_CLIENT_ID` + `REDDIT_CLIENT_SECRET` it uses the official API for full detail (Reddit sometimes refuses new API apps). |
| X / LinkedIn / Instagram saved | free | your own saved session, opt-in. See below. |

Everyone brings their own keys. Nothing is bundled.

## Install

```bash
pip install git+https://github.com/vivaanjv-lab/sourcerouter.git   # or: pip install -e . from a clone
sourcerouter ask "Is Playwright better than Selenium for scraping?"
```

### MCP (Claude Code)
```bash
claude mcp add sourcerouter -- sourcerouter-mcp
```
### MCP (Cursor / Claude Desktop / others)
```json
{ "mcpServers": { "sourcerouter": { "command": "sourcerouter-mcp",
  "env": { "GITHUB_TOKEN": "optional", "REDDIT_CLIENT_ID": "optional", "REDDIT_CLIENT_SECRET": "optional", "TAVILY_API_KEY": "optional" } } } }
```
### Skill-folder agents (Hermes etc.)
Copy `SKILL.md` into the agent's skills folder as `sourcerouter/SKILL.md` and install the CLI.

## Tools exposed
- `research(question, sources?)` -> markdown evidence report
- `read_source(url)` -> the actual content behind a result (HN thread + top comments, GitHub README/issue thread, Stack Overflow question + best answers, or page text). Refuses private/local addresses; output is untrusted text.
- `route_question(question)` -> which sources and why, no network
- `test_repo(repo_url, command, timeout?)` -> sandboxed run (needs Docker)

## Logged-in sources (X, LinkedIn, Instagram saved) - optional, off by default
```bash
pip install -e ".[social]" && playwright install chromium
sourcerouter login x            # opens a browser; YOU sign in; the session is saved locally
export SOURCEROUTER_SOCIAL=1
```
Rules enforced in code (and tested): public posts and search results only; Instagram only your own saved items (set `SOURCEROUTER_IG_USERNAME`); any messaging/DM/inbox URL is refused; 4-9 s pause between loads; daily cap of 15 page loads per site (`SOURCEROUTER_SOCIAL_DAILY_CAP`); stops at the first login wall or challenge and reports "couldn't read" without retrying. Heavy automated browsing can still get accounts flagged, so keep the cap low. Status: the X search extraction was verified against a real logged-in X page; LinkedIn and Instagram readers are implemented but not yet verified against live pages.

## Optional LLM re-ranker (off by default)
Set your own key: `SOURCEROUTER_LLM_KEY` (+ `SOURCEROUTER_LLM_PROVIDER=gemini|openai`, optional `SOURCEROUTER_LLM_MODEL`, `SOURCEROUTER_LLM_BASE_URL`). Only titles and short snippets are sent. The model returns relevance numbers that are blended 50/50 with the heuristic score; replies that are not strict numbers are discarded, so text inside a web page cannot steer the output. Without a key nothing is sent anywhere.

## Honest limits
- Trust scores and stance detection are keyword heuristics, not understanding. They are transparent on purpose. An LLM re-ranker is a planned optional layer.
- Search quality depends on keyword extraction; very short or ambiguous questions can return noise.
- Web fallback (DuckDuckGo HTML) can be rate-limited; use Tavily for reliability.
- The sandbox needs Docker. Without it `test_repo` refuses unless you pass `allow_unsafe_fallback`, which runs on the host with no isolation.

## Live smoke eval
`python demos/eval.py` runs 15 fixed questions against the live sources (output in `demos/eval_output.txt`: 15 questions; the count of questions with 3+ results from 2+ source types is printed at the end). Verified in a clean virtualenv from the built wheel (`python -m build`; `twine check` passes; not published to PyPI).

## Tests
```bash
pip install -e ".[dev]" && pytest
```
`tests/test_mcp.py` talks real MCP over stdio. `demos/` holds outputs from three live questions run through the MCP server (public search results only).

## License
MIT
