# Build log
- 04:31 v0.1: router, readers (HN, GitHub, SO, web, Reddit w/ keys), trust, cross-check, memory, sandbox, MCP, CLI, SKILL, README.
- 04:35 relevance: keyword extraction, stemming, title-weighted overlap, dedupe, off-topic filter.
- 04:35 optional LLM re-ranker (user key only; injection-safe strict numeric parse).
- 04:36 social reader (X/LinkedIn/IG-saved) via Playwright + user's saved session; DM URL guard, daily cap, challenge stop. Off by default.
- 04:37 real X search run on his logged-in session (read-only, 1 page load): selectors verified, 4 posts extracted. Found+fixed bug: post URL picked /analytics link.
Decisions: LinkedIn not tested live (not signed in on the saved browser; no sign-in attempted). Instagram saved-items reader implemented but not run live yet.
- 04:49 Reddit keyless fallback (web search restricted to reddit threads, Bing fallback); read_source tool; live eval 8/8.
- 04:44 Published v0.2 to GitHub (public). Token created via his signed-in session, used once, deleted.
- 06:47 packaging: wheel+sdist build, twine check ok, clean-venv install ok; version 0.2.0. Relevance: comparison-both-sides bonus, Show HN penalty, entity unescape. Eval 15 questions.
