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
- 12:26 sandbox: bwrap backend (read-only root, /home /root /mnt /media /srv /downloads hidden, private /tmp, no net, pid/ipc/uts ns, ulimits, die-with-parent), docker/podman kept, unsafe gated behind allow_unsafe_fallback. Real run: cloned the repo, code ran, DNS/sockets fail, /etc write refused, /home empty, repo writes ok, timeout kills. tests/test_sandbox.py (5). Suite 22 passed.
- 12:27 docs/HERMES.md (Windows install, verify script, `hermes mcp add sourcerouter --command sourcerouter-mcp`, 3 in-Hermes checks) + scripts/verify_install.py (8/8 PASS locally). README sandbox + verify sections.
- 12:28 live social checks on his logged-in session (read-only, no challenges): Instagram saved page renders signed in but its grid stays empty until the "All posts" tab is clicked; after the click 21 post links with alt captions. Fixed social.py: _reveal_saved_grid() + IG_POSTS constant, 3 fake-page tests. Public profile grid gave 12 links, hrefs username-prefixed (/instagram/reel/...).
- 12:29 LinkedIn: no sign-in needed (session already signed in, so no phone prompt). Content search is SDUI now: feed-shared-update-v2 = 0, reusable-search__result-container = 0, activity URNs = 0. Rewrote _extract_linkedin to read `main div` cards starting with "Feed post" (dedupe by text prefix, keep shortest), author from a[href*="/in/"], permalink when present else search URL + #post-N. 6 posts extracted live. Suite 26 passed.
- 12:29 packaging bug found and fixed: `dependencies` sat under [project.urls] instead of [project], so the 0.2.0 wheel declared no deps and newer setuptools refused to build. Moved it, 0.3.0 wheel+sdist build clean, twine check PASSED, fresh venv install pulls httpx 0.29 + mcp 1.30, CLI route/ask work from the wheel.
- 13:12 doc fix found while writing the source status report: README said `sourcerouter test` but the subcommand is `sandbox`, and the CLI help still said "in Docker". Both corrected; suite 26 passed.
