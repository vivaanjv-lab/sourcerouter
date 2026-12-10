"""Run a command against a repo in a throwaway directory so code is tested before it is trusted.

Isolation backends, tried in order (first available wins; override with SOURCEROUTER_SANDBOX=docker|podman|bwrap|unsafe):
  docker / podman : container, no network, 1 GB RAM, 1 CPU, repo mounted at /w
  bwrap           : bubblewrap (Linux, no root needed): read-only filesystem with /home, /root, /mnt, /media hidden, repo writable only,
                    private /tmp, NO network namespace, new PID namespace, dies with parent,
                    CPU/memory/file-size limits via ulimit
  unsafe          : plain subprocess in a temp dir with a timeout and ulimits. NOT a security boundary.
                    Used only when allow_unsafe_fallback=True.
The clone itself needs network and runs outside the sandbox (hooks disabled, depth 1).
"""
from __future__ import annotations
import os, re, shutil, subprocess, tempfile

ALLOWED_HOSTS = re.compile(r"^https://(github\.com|gitlab\.com)/[\w.\-]+/[\w.\-]+(\.git)?/?$")
LIMITS = "ulimit -t 120; ulimit -v 2097152; ulimit -f 262144; "


def available_backends() -> list[str]:
    out = []
    for b in ("docker", "podman"):
        if shutil.which(b):
            out.append(b)
    if shutil.which("bwrap") and _bwrap_works():
        out.append("bwrap")
    return out


def _bwrap_works() -> bool:
    try:
        p = subprocess.run(["bwrap", "--unshare-net", "--ro-bind", "/", "/", "true"], capture_output=True, timeout=10)
        return p.returncode == 0
    except Exception:
        return False


def _cmd(backend: str, repo: str, command: str):
    if backend in ("docker", "podman"):
        return [backend, "run", "--rm", "--network", "none", "--memory", "1g", "--cpus", "1", "-v", f"{repo}:/w:rw", "-w", "/w",
                os.environ.get("SOURCEROUTER_IMAGE", "python:3.11-slim"), "sh", "-c", command], f"{backend} (no network)"
    if backend == "bwrap":
        return ["bwrap", "--ro-bind", "/", "/", "--dev", "/dev", "--proc", "/proc", "--tmpfs", "/tmp", "--tmpfs", "/run", "--tmpfs", "/home", "--tmpfs", "/root", "--tmpfs", "/mnt", "--tmpfs", "/media", "--tmpfs", "/srv", "--tmpfs", "/downloads", "--tmpfs", "/memory",
                "--bind", repo, repo, "--chdir", repo, "--unshare-net", "--unshare-pid", "--unshare-ipc", "--unshare-uts",
                "--die-with-parent", "--new-session", "--setenv", "HOME", "/tmp",
                "sh", "-c", LIMITS + command], "bwrap (read-only fs, no network, private /tmp, pid ns)"
    return ["sh", "-c", LIMITS + command], "host subprocess (NOT isolated)"


def run_repo(repo_url: str, command: str, timeout: int = 120, allow_unsafe_fallback: bool = False, local_dir: str | None = None) -> dict:
    """local_dir: run against an existing directory instead of cloning (used by tests)."""
    work = tempfile.mkdtemp(prefix="sr-")
    try:
        repo = local_dir
        if repo is None:
            if not ALLOWED_HOSTS.match(repo_url):
                return {"ok": False, "error": "only https github.com / gitlab.com repo URLs are accepted"}
            repo = work + "/repo"
            cl = subprocess.run(["git", "-c", "core.hooksPath=/dev/null", "clone", "--depth", "1", "--no-recurse-submodules", repo_url, repo],
                                capture_output=True, text=True, timeout=90)
            if cl.returncode:
                return {"ok": False, "error": "clone failed: " + cl.stderr[-300:]}
        pref = os.environ.get("SOURCEROUTER_SANDBOX")
        backends = available_backends()
        backend = pref if pref in ("docker", "podman", "bwrap", "unsafe") else (backends[0] if backends else None)
        if backend == "unsafe" and not allow_unsafe_fallback:
            return {"ok": False, "error": "unsafe backend requires allow_unsafe_fallback=true"}
        if backend is None:
            if not allow_unsafe_fallback:
                return {"ok": False, "error": "no isolation available (need docker, podman or bubblewrap). Pass allow_unsafe_fallback=true to run on the host without isolation."}
            backend = "unsafe"
        cmd, mode = _cmd(backend, repo, command)
        try:
            p = subprocess.run(cmd, cwd=repo if backend in ("unsafe",) else None, capture_output=True, text=True, timeout=timeout)
            return {"ok": p.returncode == 0, "exit_code": p.returncode, "mode": mode, "stdout": p.stdout[-2000:], "stderr": p.stderr[-1000:]}
        except subprocess.TimeoutExpired:
            return {"ok": False, "mode": mode, "error": f"timed out after {timeout}s"}
    finally:
        shutil.rmtree(work, ignore_errors=True)
