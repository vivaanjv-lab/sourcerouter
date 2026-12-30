# sourcerouter

**Evidence for coding agents: it tells your agent whether what it found answers the question, or says it can't. Free, no API keys.**

GitHub issues, Hacker News and Stack Overflow, read without a key. MCP server, CLI and skill file. MIT. Python 3.10+.

## Real output: one answer and one refusal

![sourcerouter 0.6.0 on the uv question, full output: the ANSWERABLE verdict, eight results with score reasons, the disagreement flag, and the lines naming what could not be read](docs/cli.png)

The question: *why does uv sync fail on Python 3.13.* A model answering from memory gives a generic answer. That image is the full, uncropped output of `sourcerouter ask "why does uv sync fail on Python 3.13"`, run on 2026-12-16 with sourcerouter 0.6.0 (the Reddit path is shown as `~`). The top result is [astral-sh/uv#23239](https://github.com/astral-sh/uv/issues/23239): free-threaded Python 3.13t and a universal Windows lock.

The same verdict and top result as text:

```text
ANSWERABLE · high confidence · best E1
  7 of 8 results cover the question (from github, stackoverflow, web).
  Not checked: Reddit vote counts and comment bodies: web search returns titles and snippets only

E1  0.64  Universal Windows lock cannot sync on free-threaded Python 3.13
          why: relevance 92% of the question's terms, 3 in the title
               first-hand experience · cites evidence · names the version asked about (Python 3.13)
          https://github.com/astral-sh/uv/issues/23239
```

The score is a heuristic, and every point of it comes with its reason.

The same command, on a question nothing covers: *does the --turbo-quantum flag exist in uv sync* (it does not). Output from sourcerouter 0.6.1, 2026-12-16, trimmed to the verdict and the sources that came back empty:

```text
Question  does the --turbo-quantum flag exist in uv sync
Type      general  ·  routed to web, reddit, hn  ·  fallback added: github, stackoverflow

  NOT ANSWERABLE  ·  none confidence
    no source returned a result: github returned nothing usable, hn returned nothing, reddit
    returned nothing usable, stackoverflow returned nothing usable, web returned nothing

Evidence by source   nothing came back

No results from   routed, but came back empty
  web  returned nothing
  reddit  no Reddit threads matched: asked '--turbo-quantum flag exist uv sync'; no Reddit
  hn  Hacker News answered only the shortened query 'exist flag'; these are the closest
```

The agent is told, in the report itself, to say the sources do not answer and stop there.

[Try it](#try-it-in-two-commands) · [Connect your agent](#connect-your-agent) · [Real output](#real-output-one-answer-and-one-refusal) · [Limits](#what-it-cannot-do) · [FAQ](#faq)

## Try it in two commands

```bash
pip install git+https://github.com/vivaanjv-lab/sourcerouter.git
sourcerouter ask "why does uv sync fail on Python 3.13"
```

No account, no key. If `sourcerouter` is not found, pip put it in `~/.local/bin`; activate a venv or add that directory to `PATH`. Optional: `export GITHUB_TOKEN=...` (a token with no scopes), because anonymous GitHub search allows 10 requests a minute.

### Run this, here is what you should see

Copy it as it is, then run it:

```bash
sourcerouter ask "ruff format ignores line-length set in pyproject.toml"
```

The top of that run, on 2026-12-16 with sourcerouter 0.6.1, laid out at phone size so you can post your own:

![sourcerouter answering the ruff line-length question: ANSWERABLE, moderate confidence, six results, the top one a ruff GitHub issue](docs/run-phone.png)

## Connect your agent

Claude Code:

```bash
claude mcp add sourcerouter -- sourcerouter-mcp
```

Then ask it the same question: *"Use sourcerouter to find out why uv sync fails on Python 3.13."* It should come back with evidence ids like `[E1]` and a link, or an explicit "the sources do not answer this". If it answers from memory with no ids, the tool was not called.

Cursor, Claude Desktop, Codex CLI, Gemini CLI, Cline, Windsurf, VS Code: [docs/MCP-CLIENTS.md](docs/MCP-CLIENTS.md). Skill-folder agents such as Hermes: [docs/HERMES.md](docs/HERMES.md).

To make calling it a habit, paste this into the agent's instructions:

> Before answering any technical question from memory (an error, a version, a flag, an API, a comparison, anything that may have changed recently), call the sourcerouter `research` tool first and answer from its evidence, citing the E-numbers. If its verdict says the evidence does not answer the question, say that instead of filling the gap from memory.

How much this changes an agent's behaviour has not been measured here.

## In a real agent

The author's own run, 2026-12-16, in OpenBot with GLM-5.3, same agent and same question both times: *AI engineer vs SDE vs Data Scientist/analyst vs ML engineer.* This is not a coding question, so treat it as a stress test, not a benchmark.

Without the tool, the agent answers with a comparison table and a four-step flow (the end of its answer is below). No citations, and no statement about whether anything supports it.

![OpenBot with GLM-5.3 answering the question from memory: a comparison table, a flow diagram, four picks and a caveat about overlapping titles, with no sources](docs/openbot-without-tool.png)

With sourcerouter connected, it cited `[E2]` and added this note:

> Confidence was moderate: only 2 of 8 results really covered the question; GitHub couldn't be read (rate-limited) and Reddit had no matching threads. The ML engineer column is the weakest-evidenced one... Both top sources are career-guide articles (one is India-focused), so salaries and which to choose may not map to your market.

The answer itself barely changed. What changed is that the second one said how thin its evidence was, which is the product.

## When to use it

| you want | use |
|---|---|
| official, versioned docs and code examples | a docs tool such as Context7 |
| broad discovery, or a polished web search | Tavily, Exa, Brave, Firecrawl. Some need a key; Firecrawl's MCP has a limited free keyless tier |
| to know whether what came back actually answers *this* question, with citations and a list of what could not be read, without a key | sourcerouter |

[nocap](https://github.com/xi029/nocap) and Parallel's free MCP also gate answers on evidence. If one of them fits your setup better, use it.

## How well it finds the answer

An offline test, `make relevance`: for 17 questions a person wrote down the page that answers it, and the search results are frozen in [`evals/pool/`](evals/pool/) with the labels in [`evals/relevance.jsonl`](evals/relevance.jsonl).

- The answering page was in the results for **11 of 17** questions.
- It was in the top three for **10 of 17**, and first for 6.
- nDCG@5 is 0.604, MRR 0.727.

Six of the seventeen never reached the results at all, which is a reader problem, not a ranking one. Details and the harder numbers are in [docs/EVALS.md](docs/EVALS.md).

## Sources

| source | status |
|---|---|
| GitHub issues and repos | default, keyless |
| Hacker News | default, keyless |
| Stack Overflow | default, keyless (anonymous quota is 300 requests a day) |
| Web | default, best effort (DuckDuckGo HTML) |
| YouTube | default, keyless |
| **Reddit** | **best effort. Do not rely on it.** Reddit has closed its keyless routes; you get titles and snippets, no votes or comments. [docs/REDDIT.md](docs/REDDIT.md) |
| X, LinkedIn, Instagram saved | optional, need your own browser session, not under development |

## What it cannot do

- **It cannot find a page that search never returned.** The right page inside a project's own docs site is the hardest case. Docs pages now outrank threads that merely mention the same words, but the reader still cannot find a page search did not return. Four attempts failed; there is no free mechanism for it yet.
- **It does not understand the question.** Relevance is term matching. A result can share your words and be about something else, and the verdict inherits that. This is why it reports confidence, not a bare yes.
- **The disagreement flag is a hint.** It matches opposing words about the same topic. It can flag a pair that does not really disagree, and miss one that does.
- **It will not tell you a library is safe or a version compatible.** It tells you where to look and why a result scored what it did.
- **Datacenter and CI machines see less.** Several sources refuse those IPs.

## FAQ

**Do I need a key?** No. A GitHub token and Tavily key are optional and only raise limits or reliability.

**What does the verdict mean?** `answerable: true` means at least one result covers the question's terms; `moderate` means only one kind of source did. `answerable: false` with `low` means results came back and none covers the question. With `none`, nothing came back.

**Why is a source missing from my result?** It was rate-limited, refused, or returned nothing. Each one is named under "Read with limits" or "Skipped", with the reason.

**Why is Reddit thin?** [docs/REDDIT.md](docs/REDDIT.md). `sourcerouter reddit "r/python your question"` tests each route from your own network.

**Does it write the answer?** No. There is no model inside. It returns cited evidence and a verdict; your agent writes the answer.

**Is it safe to run `test_repo`?** It refuses to run without Docker, Podman or bubblewrap, unless you pass `allow_unsafe_fallback`, which runs on your machine with no isolation. [docs/SANDBOX.md](docs/SANDBOX.md)

## What was tested

Run on 2026-12-16 from a clean venv, Python 3.10, sourcerouter 0.6.0.

- **Test suite, offline:** `pip install -e ".[dev]" && pytest` gave 225 passed, 3 skipped.
- **Offline relevance instrument, reproducible:** `make relevance` re-ranks a frozen pool of results against hand-labelled answers. It gave 11/17 answers in the pool, 10/17 in the top three, nDCG@5 0.592. Same number every run, no network.
- **Graded routing eval, live, can drift:** `make eval` runs 20 questions against live sources and checks routing, answerability and source type, not whether the answer is right. It gave 19/20 (95%) tonight; the miss was one opinion question answered from web and YouTube when GitHub, Stack Overflow, Hacker News or Reddit was expected. Results move with source quotas and rate limits, so expect different numbers on a different day.
- **Reddit route probe, live, depends on your network:** `sourcerouter reddit "r/docker permission denied on docker.sock"` tries each route separately. From the author's test machine only web search answered; the others were refused or timed out, so it says nothing about your connection.

## Reference

CLI: `sourcerouter ask|route|read|sandbox|reddit|login`, with `ask --md` and `ask --json`. MCP tools: `research`, `read_source` (refuses private, loopback and cloud metadata addresses on every redirect hop, in both the plain and Scrapling fetch paths; output is untrusted text), `route_question`, `test_repo`.

Upgrading, optional model re-ranking, Scrapling, Monid, the frozen social readers and a known OpenFang issue: [docs/](docs/). Check `sourcerouter --version` after upgrading; a plain `pip install` of a git URL may keep the old commit, so use `pip install -U --force-reinstall --no-deps ...`.

Found a question it got wrong? [Open an issue](https://github.com/vivaanjv-lab/sourcerouter/issues) with the question, what it returned and what you expected. That is the most useful thing you can send.

The Reddit and YouTube readers follow the approach in [Agent-Reach](https://github.com/Panniantong/Agent-Reach) (MIT). No code is copied. Contributing: [CONTRIBUTING.md](CONTRIBUTING.md). MIT.

Listed on [Glama](https://glama.ai/mcp/servers/@vivaanjv-lab/sourcerouter), which also scores the server.
