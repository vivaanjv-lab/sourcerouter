"""Run after install: python scripts/verify_install.py   (or: python -m sourcerouter.verify)
Checks the CLI, three real questions against live sources, read_source, and the MCP server import."""
import json, shutil, subprocess, sys

def run(args):
    p = subprocess.run(args, capture_output=True, text=True, timeout=120)
    return p.returncode, p.stdout, p.stderr

fails = []
def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + (f"  ({detail})" if detail and not ok else ""))
    if not ok: fails.append(name)

exe = shutil.which("sourcerouter")
check("sourcerouter on PATH", bool(exe), "run: pip install ... then reopen the terminal")
mcp = shutil.which("sourcerouter-mcp")
check("sourcerouter-mcp on PATH", bool(mcp))
if exe:
    rc, out, _ = run([exe, "route", "how do I fix a docker permission denied error"])
    check("router picks GitHub/Stack Overflow for a troubleshooting question", rc == 0 and "stackoverflow" in out)
    for q in ["Is Playwright better than Selenium for scraping?",
              "How do I parse tables out of PDFs in Python?",
              "docker permission denied while trying to connect to the docker daemon socket"]:
        rc, out, err = run([exe, "ask", q, "--json", "--no-memory"])
        try:
            d = json.loads(out); n = len(d["evidence"]); srcs = {e["source"] for e in d["evidence"]}
        except Exception:
            n, srcs = 0, set()
        check(f"live question: {q[:48]}", n >= 3 and len(srcs) >= 2, f"{n} results from {sorted(srcs)}")
    rc, out, _ = run([exe, "read", "https://github.com/camelot-dev/camelot"])
    check("read_source reads a GitHub README", rc == 0 and '"ok": true' in out)
try:
    import sourcerouter.mcp_server  # noqa
    check("MCP server imports", True)
except Exception as e:
    check("MCP server imports", False, str(e))
print("\nALL PASS" if not fails else f"\n{len(fails)} FAILED: {fails}")
sys.exit(1 if fails else 0)
