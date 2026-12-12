#!/usr/bin/env python3
"""Transparent MCP stdio proxy: logs every JSON-RPC line in both directions,
then forwards it unchanged. Used so the proof bundle can show the exact tool
calls OpenFang made and the exact results sourcerouter returned.

usage: mcp_logger.py <logfile> <real-server-command> [args...]
"""
import json, os, subprocess, sys, threading, datetime

logpath = sys.argv[1]
cmd = sys.argv[2:]
os.makedirs(os.path.dirname(logpath), exist_ok=True)
lock = threading.Lock()


def log(direction, line):
    try:
        obj = json.loads(line)
    except Exception:
        obj = {"raw": line[:2000]}
    rec = {"ts": datetime.datetime.now(datetime.timezone.utc).isoformat().replace("+00:00", "Z"),
           "dir": direction, "msg": obj}
    with lock, open(logpath, "a") as f:
        f.write(json.dumps(rec) + "\n")


proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                        stderr=sys.stderr, bufsize=0)


def pump_in():
    for line in sys.stdin.buffer:
        log("client->server", line.decode("utf-8", "replace").strip())
        proc.stdin.write(line)
        proc.stdin.flush()


def pump_out():
    for line in proc.stdout:
        log("server->client", line.decode("utf-8", "replace").strip())
        sys.stdout.buffer.write(line)
        sys.stdout.buffer.flush()


t1 = threading.Thread(target=pump_in, daemon=True)
t2 = threading.Thread(target=pump_out, daemon=True)
t1.start(); t2.start()
t1.join(); t2.join()
proc.wait()
