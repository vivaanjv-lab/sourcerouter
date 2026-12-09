import asyncio, sys
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
QS = ["Is Playwright better than Selenium for scraping?",
      "How do I parse tables out of PDFs in Python?",
      "docker permission denied while trying to connect to the docker daemon socket"]
async def main():
    p = StdioServerParameters(command=sys.executable, args=["-m", "sourcerouter.mcp_server"])
    async with stdio_client(p) as (r, w):
        async with ClientSession(r, w) as s:
            await s.initialize()
            for i, q in enumerate(QS, 1):
                res = await s.call_tool("research", {"question": q})
                out = "\n".join(c.text for c in res.content if hasattr(c, "text"))
                open(f"demos/q{i}.md", "w").write(out)
                print(f"=== Q{i}: {q}\n" + "\n".join(l for l in out.splitlines() if l[:2] in ("1.","2.","3.","4.") or l.startswith(("Type","- Sources","Sources"," - ")) ))
asyncio.run(main())
