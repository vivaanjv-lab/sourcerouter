.PHONY: test eval eval-rerank eval-baseline

test:
	python -m pytest -q

# The graded eval: 20 real questions, live sources, no key needed.
eval:
	python evals/run.py --tag heuristic

# The same eval with whatever model config is in the environment (SOURCEROUTER_LLM_KEY etc).
eval-rerank:
	python evals/run.py --tag rerank

# Score an older checkout against the same cases: SRC=/path/to/old/src make eval-baseline
eval-baseline:
	python evals/run.py --tag baseline --src "$(SRC)"
