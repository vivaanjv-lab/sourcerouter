"""SQLite memory: which sources produced useful (high trust) evidence per question type."""
from __future__ import annotations
import os, sqlite3, pathlib


def _path():
    return os.environ.get("SOURCEROUTER_DB") or str(pathlib.Path.home() / ".sourcerouter" / "memory.db")


def _conn():
    p = _path()
    pathlib.Path(p).parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(p)
    c.execute("create table if not exists runs(ts real default (strftime('%s','now')), qtype text, source text, n int, avg_trust real)")
    return c


def record(qtype: str, source: str, n: int, avg_trust: float):
    with _conn() as c:
        c.execute("insert into runs(qtype,source,n,avg_trust) values(?,?,?,?)", (qtype, source, n, avg_trust))


def boosts(qtype: str) -> dict:
    """source -> weight in [-0.5, 0.5]; only after >=3 runs for that source."""
    with _conn() as c:
        rows = c.execute("select source, count(*), avg(avg_trust) from runs where qtype=? and n>0 group by source", (qtype,)).fetchall()
    return {s: max(-0.5, min(0.5, (a - 0.5))) for s, n, a in rows if n >= 3}
