"""Run a command against a repo in a throwaway directory so code is tested before it is trusted.
Uses Docker (no network, memory/cpu capped) when available, otherwise a plain subprocess in a temp dir
with a timeout. The fallback is NOT a security boundary: it is only used when the user allows it."""
from __future__ import annotations
import os, shutil, subprocess, tempfile, re

ALLOWED_HOSTS = re.compile(r"^https://(github\.com|gitlab\.com)/[\w.\-]+/[\w.\-]+(\.git)?/?$")


def run_repo(repo_url: str, command: str, timeout: int = 120, allow_unsafe_fallback: bool = False) -> dict:
    if not ALLOWED_HOSTS.match(repo_url):
        return {"ok": False, "error": "only https github.com / gitlab.com repo URLs are accepted"}
    work = tempfile.mkdtemp(prefix="sr-")
    try:
        cl = subprocess.run(["git", "clone", "--depth", "1", repo_url, work + "/repo"], capture_output=True, text=True, timeout=90)
        if cl.returncode:
            return {"ok": False, "error": "clone failed: " + cl.stderr[-300:]}
        if shutil.which("docker"):
            cmd = ["docker", "run", "--rm", "--network", "none", "--memory", "1g", "--cpus", "1", "-v", f"{work}/repo:/w:rw", "-w", "/w",
                   "python:3.11-slim", "sh", "-c", command]
            mode = "docker (no network)"
        elif allow_unsafe_fallback:
            cmd = ["sh", "-c", command]
            mode = "host subprocess (NOT isolated)"
        else:
            return {"ok": False, "error": "Docker not found. Install Docker, or pass allow_unsafe_fallback=true to run on the host without isolation."}
        try:
            p = subprocess.run(cmd, cwd=work + "/repo", capture_output=True, text=True, timeout=timeout)
            return {"ok": p.returncode == 0, "exit_code": p.returncode, "mode": mode, "stdout": p.stdout[-2000:], "stderr": p.stderr[-1000:]}
        except subprocess.TimeoutExpired:
            return {"ok": False, "mode": mode, "error": f"timed out after {timeout}s"}
    finally:
        shutil.rmtree(work, ignore_errors=True)
