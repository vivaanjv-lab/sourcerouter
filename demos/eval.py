"""Live smoke eval: runs a fixed question set, reports routing, source mix, top-result relevance, failures."""
import json, sys, time
from sourcerouter import engine
QS = [
 "Is Playwright better than Selenium for scraping?",
 "How do I parse tables out of PDFs in Python?",
 "docker permission denied while trying to connect to the docker daemon socket",
 "Is Cursor worth it vs Claude Code?",
 "best open source alternative to Notion",
 "rust vs go for backend services",
 "pandas SettingWithCopyWarning how to fix",
 "SQLite vs Postgres for a small side project",
 "OpenAI announced new model this week",
 "Is Bun ready for production?",
 "how to reduce Docker image size for Python apps",
 "benchmark of vector databases for RAG",
 "Next.js app router vs pages router",
 "ModuleNotFoundError No module named torch after pip install",
 "best note taking app for students",
]
rows = []
for q in QS:
    t = time.time()
    r = engine.research(q, use_memory=False)
    ev = r["evidence"]
    rows.append({"q": q, "type": r["question_type"], "sources": sorted({e["source"] for e in ev}),
                 "n": len(ev), "top": [e["title"][:70] for e in ev[:3]], "unread": list(r["could_not_read"]), "secs": round(time.time() - t, 1)})
    time.sleep(2)
print(json.dumps(rows, indent=1))
ok = sum(1 for r in rows if r["n"] >= 3 and len(r["sources"]) >= 2)
print(f"\n{ok}/{len(rows)} questions returned >=3 results from >=2 source types")
