"""Speaks real MCP over stdio to the server, like a coding agent would."""
import asyncio, json, sys
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


def test_mcp_tools_and_call():
    async def go():
        params = StdioServerParameters(command=sys.executable, args=["-m", "sourcerouter.mcp_server"])
        async with stdio_client(params) as (r, w):
            async with ClientSession(r, w) as s:
                await s.initialize()
                names = {t.name for t in (await s.list_tools()).tools}
                assert {"research", "route_question", "test_repo"} <= names
                res = await s.call_tool("route_question", {"question": "how to parse pdf in python"})
                text = json.dumps([c.text for c in res.content if hasattr(c, "text")])
                assert "github" in text
    asyncio.run(go())
