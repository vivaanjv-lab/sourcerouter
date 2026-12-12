#!/usr/bin/env python3
"""One-command screenshots of the OpenFang dashboard and an agent's chat view.

usage: python3 shots.py <outdir> <agent-name> [label]

Writes <outdir>/01-dashboard-agents.png and <outdir>/02-<label>-agent-chat.png.
The chat capture scrolls the transcript to the bottom first, so the answer is in
frame rather than the header.
"""
import base64
import json
import os
import subprocess
import sys
import time
import urllib.request

import websocket

CHROME = "/usr/bin/google-chrome"
OUT = sys.argv[1] if len(sys.argv) > 1 else "/tmp/shots"
AGENT = sys.argv[2] if len(sys.argv) > 2 else "source-router"
LABEL = sys.argv[3] if len(sys.argv) > 3 else "agent"
os.makedirs(OUT, exist_ok=True)

proc = subprocess.Popen(
    [CHROME, "--headless=new", "--disable-gpu", "--no-sandbox", "--hide-scrollbars",
     "--window-size=1440,1100", "--remote-debugging-port=9222",
     "--user-data-dir=/tmp/chrome-shots"],
    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

ws_url = None
for _ in range(40):
    try:
        ws_url = json.load(urllib.request.urlopen("http://127.0.0.1:9222/json/version", timeout=2))["webSocketDebuggerUrl"]
        break
    except Exception:
        time.sleep(0.5)
if not ws_url:
    print("no cdp endpoint")
    sys.exit(1)

ws = websocket.create_connection(ws_url, timeout=30)
_id = [0]


def send(method, params=None, session=None):
    _id[0] += 1
    msg = {"id": _id[0], "method": method, "params": params or {}}
    if session:
        msg["sessionId"] = session
    ws.send(json.dumps(msg))
    while True:
        r = json.loads(ws.recv())
        if r.get("id") == _id[0]:
            return r


tid = None
for t in send("Target.getTargets")["result"]["targetInfos"]:
    if t["type"] == "page":
        tid = t["targetId"]
if not tid:
    tid = send("Target.createTarget", {"url": "about:blank"})["result"]["targetId"]
sess = send("Target.attachToTarget", {"targetId": tid, "flatten": True})["result"]["sessionId"]
send("Page.enable", session=sess)
send("Runtime.enable", session=sess)


def goto(url, wait=7):
    send("Page.navigate", {"url": url}, session=sess)
    time.sleep(wait)


def js(expr):
    r = send("Runtime.evaluate", {"expression": expr, "returnByValue": True, "awaitPromise": True}, session=sess)
    return r.get("result", {}).get("result", {}).get("value")


def shot(name):
    r = send("Page.captureScreenshot", {"format": "png"}, session=sess)
    path = os.path.join(OUT, name)
    open(path, "wb").write(base64.b64decode(r["result"]["data"]))
    print("saved", path)


goto("http://127.0.0.1:4200/#agents")
shot("01-dashboard-agents.png")

js("""(() => {
  const els = [...document.querySelectorAll('div,button,a,li')];
  const t = els.find(e => e.innerText && e.innerText.trim().split('\\n')[0].toLowerCase() === '%s');
  if (t) { t.click(); return 'clicked'; }
  const any = els.find(e => e.innerText && e.innerText.includes('%s'));
  if (any) { any.click(); return 'clicked-parent'; }
  return 'not-found';
})()""" % (AGENT, AGENT))
time.sleep(6)

# scroll the transcript so the answer sits in frame
js("""(() => {
  const all = [...document.querySelectorAll('div')];
  const scrollers = all.filter(e => e.scrollHeight > e.clientHeight + 40);
  scrollers.forEach(e => { e.scrollTop = e.scrollHeight; });
  return scrollers.length;
})()""")
time.sleep(2)
shot("02-%s-agent-chat.png" % LABEL)
print("text:", (js("document.body.innerText") or "")[:260].replace("\n", " | "))
ws.close()
proc.terminate()
