.PHONY: test eval eval-rerank eval-baseline relevance relevance-capture relevance-baseline

PYTHON ?= python

test:
	$(PYTHON) -m pytest -q

# The graded eval: 20 real questions, live sources, no key needed.
eval:
	$(PYTHON) evals/run.py --tag heuristic

# The same eval with whatever model config is in the environment (SOURCEROUTER_LLM_KEY etc).
eval-rerank:
	$(PYTHON) evals/run.py --tag rerank

# Score an older checkout against the same cases: SRC=/path/to/old/src make eval-baseline
eval-baseline:
	$(PYTHON) evals/run.py --tag baseline --src "$(SRC)"

# The relevance instrument: offline, deterministic, graded on the page that actually answers each
# question. Reads the frozen pool in evals/pool, so it needs no network and gives the same number.
relevance:
	$(PYTHON) evals/relevance.py --tag relevance

# Re-freeze the pool from the live sources (network). Say when you did it in the report.
relevance-capture:
	$(PYTHON) evals/capture.py

# The same instrument against an older checkout: SRC=/path/to/old/src make relevance-baseline
relevance-baseline:
	$(PYTHON) evals/relevance.py --tag relevance-before --src "$(SRC)"
