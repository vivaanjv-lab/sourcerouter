from __future__ import annotations
from mcp.server.fastmcp import FastMCP
from . import engine, router, sandbox

mcp = FastMCP("sourcerouter")


@mcp.tool()
def research(question: str, sources: list[str] | None = None) -> str:
    """Research a question: picks the best source types (GitHub, Hacker News, Stack Overflow, Reddit, web),
    reads them, scores trust with reasons, and shows disagreements. Returns markdown with links.
    Use for opinions, comparisons, 'how do I', troubleshooting, and news. Sources that could not be read are listed, never guessed."""
    return engine.render_markdown(engine.research(question, sources))


@mcp.tool()
def route_question(question: str) -> dict:
    """Show which sources would be used for a question and why. No network calls."""
    qt, plan = router.route(question)
    return {"type": qt, "sources": [{"source": a, "why": b} for a, b in plan]}


@mcp.tool()
def test_repo(repo_url: str, command: str, timeout: int = 120) -> dict:
    """Clone a public GitHub/GitLab repo and run a command in a Docker sandbox with no network. Use to verify found code works before recommending it."""
    return sandbox.run_repo(repo_url, command, timeout)


def main():
    mcp.run()


if __name__ == "__main__":
    main()
