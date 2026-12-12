# Proof: sourcerouter running inside OpenFang

Real runs, captured as they happened on 2026-12-12. No staged output, no hand-edited answers. Failed
runs are kept next to the good ones.

## Versions

- OpenFang 0.6.9 (`RightNow-AI/openfang`, release binary `openfang-x86_64-unknown-linux-gnu.tar.gz`,
  tarball sha256 `4309b0bc…7602`), daemon on `127.0.0.1:4200`.
- sourcerouter 0.3.0 at commit `8bd9c61823e3b1a65d34e38ef8407e6af136dcb3` (`main`), editable install in
  a venv, registered in OpenFang as an MCP stdio server named `sourcerouter`.
- Agent: `source-router` (OpenFang agent manifest in this folder's parent setup), model
  `nvidia/mistralai/mistral-large-4-1t-a52b` through NVIDIA NIM.
- Call path: `POST /api/agents/<id>/message` → OpenFang agent loop → MCP stdio → `sourcerouter-mcp` →
  public sources → back to the model → answer.

## What passed

Two runs came back with real sources and the agent's answer used them, with URLs and trust scores.

| Run | Question | Sources returned | Wall clock | OpenFang tokens |
|---|---|---|---|---|
| `run-05-playwright-docker` | How do I fix the "No usable sandbox" error running Playwright Chromium in Docker as root? | 1 GitHub issue (trust 0.51) | 58.4 s | 10,877 in / 690 out, 2 iterations |
| `run-07-rust-vs-python` | Is Rust worth it for a small CLI tool instead of Python? | 5: three Reddit threads, one Medium post, one GitHub repo (trust 0.33–0.37) | 31.9 s | 11,078 in / 708 out, 2 iterations |

`run-07` is the clearest single piece of evidence: the tool returned a 2,632-character research report
with routing, evidence and trust reasons, and the agent's answer quotes the specific threads with their
trust scores, flags that the two highest-trust hits were off-topic, and says Reddit content could only be
read partially (403).

## What did not pass

| Run | Question | Outcome |
|---|---|---|
| `run-01-ruff-vs-flake8` | Ruff vs Flake8 for a new project | tool called, zero readable evidence, agent said so |
| `run-02-uv-vs-pip` | Is uv really faster than pip in 2026 | tool called, zero readable evidence |
| `run-03-playwright-docker` | Playwright sandbox error (first try) | GitHub search answered 422, Reddit skipped, nothing readable |
| `run-04-playwright-sandbox` | same question, second try | tool called, zero readable evidence |
| `run-06-uv-vs-poetry` | Does uv support lockfiles/workspaces like poetry | tool called; Reddit 403, web returned titles only, zero evidence |
| `attempts/…` | earlier attempts | HTTP 500 (NVIDIA 503 queue overload) and HTTP 400 (`duplicate field reasoning_content`) |

The zero-evidence runs are not wiring failures: the MCP call was made and answered every time (see
`logs/mcp-rpc.log`), and the agent refused to invent sources when the payload was empty.

## Screenshots

- `screenshots/01-dashboard-agents.png` - the dashboard, 31 agents running, v0.6.9.
- `screenshots/02-run-07-sourced-agent-chat.png` - source-router's chat: the question, the
  `mcp_sourcerouter_research` call with its input, the 2,632-char result, and the answer citing five
  sources with trust scores.
- `screenshots/02-run-06-empty-evidence-agent-chat.png` - the same view for a run where the tool
  returned nothing: question, call, empty result, and an answer that says it has no sources.
- `screenshots/02-run-05-agent-answer.png` - the first sourced run, one GitHub source at trust 0.51.

## How the MCP traffic is proven

`mcp_logger.py` is a transparent stdio proxy: it logs every JSON-RPC line between OpenFang and
`sourcerouter-mcp` and forwards it unchanged. OpenFang is configured to launch the proxy instead of the
server binary, so `logs/mcp-rpc.log` is the actual traffic, including each `tools/call` argument and each
returned payload. The daemon log independently shows the tool list handed to the model:
`Tools selected for LLM request agent=source-router tool_names=[…, "mcp_sourcerouter_research",
"mcp_sourcerouter_route_question", "mcp_sourcerouter_read_source"]`.

## Reproduce

1. OpenFang 0.6.9 running with this MCP block in `config.toml`:

   ```toml
   [[mcp_servers]]
   name = "sourcerouter"
   timeout_secs = 120
   env = []

   [mcp_servers.transport]
   type = "stdio"
   command = "<venv>/bin/python"
   args = ["<this folder>/mcp_logger.py", "<log path>", "<venv>/bin/sourcerouter-mcp"]
   ```

2. An agent whose `[capabilities] tools` list includes the three `mcp_sourcerouter_*` names.
3. `POST http://127.0.0.1:4200/api/agents/<agent-id>/message` with `{"message": "<question>"}`.
   `run.sh` in this folder does that and saves `question.txt`, `response.json`, `session.json`,
   `timing.json`, `http_code.txt` per run.
4. Read `<log path>` for the exact MCP frames.

## What did not work, and why

- **NVIDIA NIM rejects OpenFang's reasoning fields.** OpenFang 0.6.9 sends both `reasoning` and
  `reasoning_content` on assistant turns; NVIDIA's gateway aliases the two and answers
  `400 duplicate field reasoning_content` on the second turn. A small local shim strips the duplicate
  and forwards everything else untouched. The shim is in the model path, not the tool path. Anyone
  reproducing this on a different provider may not need it.
- **NVIDIA free tier rate-limits.** `503` queue overload on `moonshotai/kimi-k3.1-pro`, `429 Too Many
  Requests` after a few tool-calling turns.
- **Reddit's own JSON answers 403 from this sandbox IP.** sourcerouter falls back to web search restricted
  to reddit.com, which yields titles and links but no vote counts. This shows up in the runs.
- **Web search throttles in bursts.** Several calls in quick succession returned nothing; spacing the
  runs minutes apart is what produced the sourced runs above.
- **Weak models loop.** `minimaxai/minimax-m3.1-flash` kept calling tools and never answered (41 messages
  at the worst point); `mistral-large` follows a one-call-then-answer instruction.

## Not verified

- Providers other than NVIDIA NIM, and models other than the two named above.
- `mcp_sourcerouter_test_repo` (needs Docker, not installed here).
- Anything requiring keys beyond the one model key: no GitHub token, no Tavily key, no Reddit app.
