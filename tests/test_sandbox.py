import os, shutil, pytest
from sourcerouter import sandbox

pytestmark = pytest.mark.skipif("bwrap" not in sandbox.available_backends() and not shutil.which("docker"), reason="no isolation backend")


def run(tmp_path, cmd, **kw):
    (tmp_path / "t.py").write_text("print('hello from repo')")
    return sandbox.run_repo("", cmd, 30, local_dir=str(tmp_path), **kw)


def test_runs_repo_code(tmp_path):
    r = run(tmp_path, "python3 t.py")
    assert r["ok"] and "hello from repo" in r["stdout"]


def test_no_network(tmp_path):
    r = run(tmp_path, "python3 -c \"import socket;socket.create_connection(('1.1.1.1',53),3)\"")
    assert not r["ok"]


def test_cannot_write_outside_repo(tmp_path):
    r = run(tmp_path, "echo x > /etc/sr_pwned")
    assert not r["ok"] and not os.path.exists("/etc/sr_pwned")
    assert run(tmp_path, "echo ok > out.txt")["ok"] and (tmp_path / "out.txt").exists()


def test_home_hidden(tmp_path, monkeypatch):
    if "bwrap" not in sandbox.available_backends():
        pytest.skip("bwrap-specific")
    monkeypatch.setenv("SOURCEROUTER_SANDBOX", "bwrap")
    r = run(tmp_path, "ls /home | wc -l")
    assert r["ok"] and r["stdout"].strip() == "0"


def test_no_backend_refuses_without_flag(tmp_path, monkeypatch):
    monkeypatch.setattr(sandbox, "available_backends", lambda: [])
    monkeypatch.delenv("SOURCEROUTER_SANDBOX", raising=False)
    r = run(tmp_path, "echo hi")
    assert not r["ok"] and "no isolation" in r["error"]
