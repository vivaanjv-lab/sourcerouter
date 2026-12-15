# relevance: relevance

Frozen pool: `/tmp/sr/evals/pool`. 17 graded questions, the page that answers each one labelled by hand in `evals/relevance.jsonl`.

| measure | result | what it grades |
|---|---|---|
| answer in the pool | 11/17 (65%) | the readers and the query they were sent |
| answer in the shown top 1 | 5/17 | the ranker |
| answer in the shown top 3 | 9/17 | the ranker |
| answer in the shown top 5 | 9/17 | the ranker |
| MRR (gold in pool) | 0.636 | ordering, among cases the readers found |
| nDCG@5 (gold in pool) | 0.545 | ordering with graded labels |

A case whose answer never reached the pool counts as a miss in the top-k rows: a ranker cannot show what the readers did not bring back. Read the two rows together, not the top-k row alone.

| id | answer in pool | rank shown | nDCG | top of the shown list |
|---|---|---|---|---|
| q01 | yes | #2 | 0.63 | [stackoverflow] Docker: Got permission denied while trying to connect to the Doc |
| q02 | **no** | not in pool | 0.00 | [github] P0 security acceptance: isolated Chromium computer-use sandbox f |
| q03 | yes | #2 | 0.24 | [hn] Show HN: Pyscn – Python code quality analyzer for vibe coders |
| q04 | yes | #1 | 1.00 | [stackoverflow] How to deal with SettingWithCopyWarning in Pandas |
| q05 | yes | in pool, not shown | 0.00 | [stackoverflow] ModuleNotFoundError: No module named 'tools.nnwrap' |
| q07 | yes | in pool, not shown | 0.00 | [stackoverflow] Docker Image > 1GB in size from python:3.8.3-alpine |
| q08 | yes | #2 | 0.63 | [web] SQLite vs Postgres for a Side Project That Might Grow |
| q09 | **no** | not in pool | 0.00 | [hn] Building scalable back end services with Rust and PostgreSQL |
| q10 | yes | #1 | 1.00 | [web] App Router vs Pages Router in Next.js — a deep, practical guide |
| q11 | yes | #1 | 0.76 | [stackoverflow] Async fixtures with pytest |
| q12 | yes | #1 | 0.76 | [web] Asynchronous Tasks with FastAPI and Celery | TestDriven.io |
| q13 | **no** | not in pool | 0.00 | [github] Upgrade: ESLint v9 flat config → latest |
| q14 | yes | #2 | 0.24 | [stackoverflow] How do you find the disk size of a Postgres / PostgreSQL table a |
| q15 | yes | #1 | 0.73 | [hn] Linus on git rebase and merge (2009) |
| q16 | **no** | not in pool | 0.00 | [stackoverflow] Getting "CrashLoopBackOff" as status of deployed pod |
| q17 | **no** | not in pool | 0.00 | [stackoverflow] Cannot use React 19 new `use` hook |
| q18 | **no** | not in pool | 0.00 | [stackoverflow] Python 3.13 REPL key-binding ctrl+arrows not working |
