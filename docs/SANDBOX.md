# Sandbox (`test_repo`)

`test_repo` clones a repo at depth 1 (hooks disabled) and runs one command inside it, then throws the directory away. Isolation is picked automatically, first available wins:

| backend | isolation |
|---|---|
| `docker` / `podman` | container, `--network none`, 1 GB RAM, 1 CPU, repo mounted at `/w` |
| `bwrap` (bubblewrap, Linux, no root) | read-only root filesystem, `/home /root /mnt /media /srv /downloads` hidden, private `/tmp`, no network namespace, own PID namespace, dies with the parent, CPU/memory/file-size ulimits |
| `unsafe` | plain subprocess with a timeout and ulimits. **Not a security boundary.** Only with `allow_unsafe_fallback=true` |

Override with `SOURCEROUTER_SANDBOX=docker|podman|bwrap|unsafe`. With no backend available it refuses instead of running code on your machine.

```bash
sourcerouter sandbox https://github.com/some/repo "pytest -q"
```
Verified on a real run: cloned a repo, executed its code in `bwrap`, confirmed outbound DNS and sockets fail, `/etc` writes are refused, `/home` is empty, writes inside the repo work, and a hung command is killed at the timeout (`tests/test_sandbox.py`, 5 tests).
