# Using sourcerouter in Hermes (Windows, PowerShell)

## 1. Install (no git needed)
```powershell
pip install https://github.com/vivaanjv-lab/sourcerouter/archive/refs/heads/main.zip
sourcerouter route "is cursor worth it vs claude code"
```
If `sourcerouter` is not found, close and reopen PowerShell (pip's Scripts folder must be on PATH).

## 2. Verify before wiring it into Hermes
```powershell
curl.exe -L -o verify_install.py https://raw.githubusercontent.com/vivaanjv-lab/sourcerouter/main/scripts/verify_install.py
python verify_install.py
```
Expect `ALL PASS`. It runs three real questions against live sources.

## 3. Add it to Hermes as an MCP server
```powershell
hermes mcp add sourcerouter --command sourcerouter-mcp
hermes mcp test sourcerouter
```
If `hermes mcp add` cannot find the command, use the full path from `where.exe sourcerouter-mcp`.
Manual alternative: `hermes config edit`, then add
```yaml
mcp_servers:
  sourcerouter:
    command: "sourcerouter-mcp"
    timeout: 120
```
Start a new Hermes session (or `/reload mcp`).

## 4. Optional skill file
Copy `SKILL.md` from the repo into Hermes' skills folder as `sourcerouter\SKILL.md` so Hermes knows when to call the tool.

## 5. Verify inside Hermes (paste these three)
1. `Use sourcerouter to find out whether Playwright is better than Selenium for scraping. Show the sources and any disagreement.`
   Expect: a `research` tool call, 3+ linked results, a routing note (opinion), Reddit threads via web search.
2. `Use sourcerouter: docker permission denied while trying to connect to the docker daemon socket. Then read the top Stack Overflow result with read_source and summarize the fix.`
   Expect: `research` then `read_source`, answer citing the accepted fix (add user to docker group).
3. `Use sourcerouter to research how to parse tables out of PDFs in Python and tell me which library to use and why.`
   Expect: camelot or similar in the evidence, with links.
Failure signs: Hermes answers without calling the tool (check `hermes mcp test sourcerouter`), or "couldn't read" lines (a source was rate limited; retry later).

## Notes
- Free, no keys needed. Optional env vars: `GITHUB_TOKEN`, `TAVILY_API_KEY`, `SOURCEROUTER_LLM_KEY`.
- `test_repo` needs an isolation backend. On Windows install Docker Desktop (or run inside WSL where bubblewrap works). Without one it refuses rather than running code unsafely.
- X/LinkedIn/Instagram reading is off by default. Do not enable it unless you want it.
