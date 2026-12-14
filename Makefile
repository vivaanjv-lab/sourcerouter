.PHONY: test eval eval-rerank eval-baseline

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
