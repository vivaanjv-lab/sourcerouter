# Set up sourcerouter in your MCP client

sourcerouter runs as a local stdio MCP server. Every client below starts the same command, `sourcerouter-mcp`, and gives your agent four tools: `research`, `route_question`, `read_source` and `test_repo`.

Sources are free: Hacker News, GitHub, Stack Overflow, web search and Reddit need no account. Every key is optional and none of them cost money. Nothing here implies a paid service.

## Before any client

```bash
pipx install git+https://github.com/vivaanjv-lab/sourcerouter.git   # or: pip install git+...
which sourcerouter-mcp        # Windows: where sourcerouter-mcp
```

Copy the path that prints. Desktop apps often start with a thinner `PATH` than your shell, so if a client says the server failed to start, paste that absolute path in place of `sourcerouter-mcp`.

Python 3.10 or newer is required.

The shared stdio block, used by every client below that takes JSON:

```json
{
  "mcpServers": {
    "sourcerouter": {
      "command": "sourcerouter-mcp"
    }
  }
}
```

Add an `env` object inside the `sourcerouter` entry only if you want optional keys (see the end).

## Claude Code

```bash
claude mcp add sourcerouter -- sourcerouter-mcp
```

That writes to local scope, meaning the folder you ran it in. For every project:

```bash
claude mcp add --scope user sourcerouter -- sourcerouter-mcp
```

Verify: `claude mcp list` shows `sourcerouter` with a connected status, and `/mcp` inside a session lists its tools.

Docs: https://docs.claude.com/en/docs/claude-code/mcp

## Claude Desktop

Edit the config file (Settings, Developer tab, Edit Config):

- macOS: `~/Library/Application Support/Claude/claude_desktop_config.json`
- Windows: `%APPDATA%\Claude\claude_desktop_config.json`
- Linux: `~/.config/Claude/claude_desktop_config.json`

```json
{
  "mcpServers": {
    "sourcerouter": {
      "command": "sourcerouter-mcp"
    }
  }
}
```

Fully quit Claude Desktop and reopen it, since the config is read at startup. Verify: the tools indicator in the chat box (the "+" button, then Connectors) lists sourcerouter and its tools, and Settings, Developer shows it running.

Docs: https://modelcontextprotocol.io/docs/develop/connect-local-servers

## Codex CLI

```bash
codex mcp add sourcerouter -- sourcerouter-mcp
```

Or edit `~/.codex/config.toml` directly (project scope: `.codex/config.toml` in a trusted project):

```toml
[mcp_servers.sourcerouter]
command = "sourcerouter-mcp"
args = []
```

Verify: `codex mcp list` shows sourcerouter as enabled.

Docs: https://developers.openai.com/codex/mcp

## Gemini CLI

Edit `~/.gemini/settings.json` (project scope: `.gemini/settings.json`):

```json
{
  "mcpServers": {
    "sourcerouter": {
      "command": "sourcerouter-mcp"
    }
  }
}
```

Verify: run `gemini`, then `/mcp`. sourcerouter should appear with its tools listed.

Docs: https://github.com/google-gemini/gemini-cli/blob/main/docs/tools/mcp-server.md

## Cursor

Global config `~/.cursor/mcp.json` for every project, or `.cursor/mcp.json` inside one project:

```json
{
  "mcpServers": {
    "sourcerouter": {
      "command": "sourcerouter-mcp"
    }
  }
}
```

Verify: Cursor Settings, MCP shows sourcerouter with a green dot and a tool count, and the tools appear in a chat after you enable them.

Docs: https://cursor.com/docs/mcp

## Cline

In the Cline panel, open the MCP Servers view, then Configure MCP Servers, which opens the settings JSON. In the CLI, the same file lives at `~/.cline/data/settings/cline_mcp_settings.json` (override with `CLINE_MCP_SETTINGS_PATH`).

```json
{
  "mcpServers": {
    "sourcerouter": {
      "command": "sourcerouter-mcp"
    }
  }
}
```

Verify: the server appears in the MCP Servers list with its tools, and one tool call returns. In the CLI: `cline config mcp --json` lists it.

Docs: https://docs.cline.bot/mcp/configuring-mcp-servers

## Windsurf

Cascade's config file, opened from the MCP menu with Open MCP config file:

- macOS and Linux: `~/.config/devin/mcp_config.json`
- Windows: `%AppData%/devin/mcp_config.json`

```json
{
  "mcpServers": {
    "sourcerouter": {
      "command": "sourcerouter-mcp"
    }
  }
}
```

Verify: press the refresh button in Cascade's MCP menu after saving, then the server shows as connected with its tools. Note the editor's separate discovery file `~/.codeium/windsurf/mcp_config.json` is only read when `chat.mcp.discovery.enabled` is on, so put the server in the `devin` file above.

Docs: https://docs.devin.ai/windsurf/plugins/cascade/mcp

## VS Code

Current VS Code (Copilot harness) reads a portable `mcpServers` object, at the workspace root in `.mcp.json` or in the Copilot user `mcp-config.json`:

```json
{
  "mcpServers": {
    "sourcerouter": {
      "type": "stdio",
      "command": "sourcerouter-mcp",
      "tools": ["*"]
    }
  }
}
```

The older `.vscode/mcp.json` file with a top-level `servers` object belongs to the deprecated Local harness and is being removed in February 2027, so use the portable form above for a new setup.

Verify: run Chat: Open Customizations and select MCP Servers, or MCP: List Servers, and sourcerouter shows as running with its tools.

Docs: https://code.visualstudio.com/docs/copilot/reference/mcp-configuration

## Does it work? One prompt per client

Paste this after connecting:

> Use route_question on "why is my postgres query slow" and tell me which sources it picked.

A connected server answers with a question type and a source list, with no network call. If the client instead says it has no such tool, the server did not start: check the path from `which sourcerouter-mcp`, then restart the client.

Then a real read:

> Use research on "is Playwright better than Selenium for scraping" and keep the links.

That returns markdown with links, a trust score per result and any sources it could not read.

## Two limits worth knowing before you install

1. **The social readers only work on your own machine.** X, LinkedIn and Instagram saved items are read through your own logged-in browser session, which lives on your computer. Run the server locally and keep that session there. A server hosted somewhere else cannot use those readers, and they are off by default anyway (`SOURCEROUTER_SOCIAL=1` plus a saved session per site, see the README).
2. **ChatGPT web cannot use this server as it stands.** ChatGPT's web connectors take a remote URL, and sourcerouter ships as a local stdio command with no hosted endpoint. Claude Code, Claude Desktop, Codex CLI, Gemini CLI, Cursor, Cline, Windsurf and VS Code all run local stdio servers, which is why they are listed here.

## Optional keys (all free, none required)

| Variable | What it improves |
|---|---|
| `GITHUB_TOKEN` | Higher GitHub API limits |
| `REDDIT_CLIENT_ID` + `REDDIT_CLIENT_SECRET` | Reddit via the official API, with vote counts and comment text. Without them Reddit runs through a keyless web-search fallback. |
| `TAVILY_API_KEY` | More reliable web search on its free tier |
| `SOURCEROUTER_SOCIAL=1` | Turns on the logged-in social readers |

Put them in the `env` object of the same entry:

```json
{
  "mcpServers": {
    "sourcerouter": {
      "command": "sourcerouter-mcp",
      "env": { "GITHUB_TOKEN": "ghp_your_own_token" }
    }
  }
}
```

Codex uses TOML instead:

```toml
[mcp_servers.sourcerouter]
command = "sourcerouter-mcp"
args = []

[mcp_servers.sourcerouter.env]
GITHUB_TOKEN = "ghp_your_own_token"
```
