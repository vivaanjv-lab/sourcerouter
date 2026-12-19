# Evals


Three proof questions cannot tell you whether a change helped. `evals/questions.jsonl` holds twenty
real developer questions with graded expectations, and `evals/run.py` scores the tool against them.

Each case declares what a good run looks like: the question type the router should pick, whether the
evidence should be answerable at all, which source types should appear in the top five, and which terms
the top results should mention. A case passes only when every check passes. Two of the twenty are
unanswerable on purpose (a flag and a product that do not exist), and a tool that answers them is
failing, so they are scored on refusing and saying why.

The expectations are things a real source can be checked against ("a Docker permission error should be
answered from Stack Overflow or GitHub"), never a sentence the tool is supposed to produce, so the set
does not reward the tool for agreeing with itself and does not decay as pages are edited.

```bash
make eval                     # heuristic only, no key needed, works from a bare clone (no install)
make eval-rerank              # the same cases with your key configured
SRC=/path/to/old/src make eval-baseline   # score another checkout
```

Reports land in `evals/reports/`. Measured 2026-12-19 after the documentation boost was retuned to 0.14 (from 0.18, which cost 0.010 nDCG@5
on this pool): the full 20 questions were run as two halves of 9 and 11 cases, because one run of all 20
exceeds the time a single command is given here, and both halves passed every check (20/20, 0 skipped). A
single-run number for this code is not available yet, so treat that one as a pass/fail check rather than a
timing figure.

The rows below carry the date each was taken, because a pass rate
without a date is a claim about a network. The newest run of the code as it stands is in the README
(19/20, 2026-12-16); the rows here are the 2026-12-15 history that led to it:

| build | pass rate | notes |
|---|---|---|
| `a63c40a` (before this work) | **13/20 (65%)** | answered both unanswerable questions, and missed the terms or source on four more |
| this build, heuristic | **20/20 (100%)** | after the routing commit fixed the two classifier misses (fresh source quotas) |
| this build, heuristic, second run | **17/17 graded (100%), 3 skipped** | Stack Overflow answered 429 (its anonymous quota, spent by this project's own testing) and DuckDuckGo challenged the web reader; a case whose expected source is unavailable is reported as skipped, never counted as a pass |
| this build, reranker on (8 of the 20 cases, same cases both ways) | **8/8** vs heuristic **8/8** | the model changed no pass/fail result, and cost 16.3 s per question against 2.4 s |

### Does the model actually answer better?

`evals/quality.py` grades the evidence itself against a fixed 0-3 rubric (3 = the results contain the
answer a reader could act on, 0 = off topic) with a model that is **not** the one doing the re-ranking,
and the condition is never named in the judge's prompt. Nine questions, run both ways:

| condition | mean score | full marks | seconds per question |
|---|---|---|---|
| heuristic | 2.00 | 3/9 | 2.9 |
| model (glm-5.3-flash re-rank) | 2.00 | 3/9 | 15.8 |

The model changed no score on any question and cost five times the latency. That is the honest reading,
and it is why the model layer stays off by default: on this instrument it has not earned its cost. Nine
questions and a small judge model are a coarse instrument (it cannot tell "the answer is there" from
"nearly there"), so treat this as "no evidence of improvement yet", not "proven useless".

That last row is the honest reading of the model layer so far: these checks are already satisfied by
the heuristic, so the set cannot show a relevance improvement, only a regression, and it did not show
one. A set that measures answer quality would need a human or a model grading the written answer, which
is a different instrument.

The delta is real but read it carefully: two of the five are the verdict refusing questions that have
no answer, and the other three are ranking movement I have not isolated to a single change. The eval is
the instrument, not a proof of any one commit.

### Does the evidence contain the answer? (relevance instrument)

Neither instrument above can see relevance. The graded eval is satisfied by a list that mentions the
question's words, and the quality judge is a coarse model score on nine questions. So `evals/relevance.py`
grades the thing itself: for seventeen of the twenty questions, a person wrote down the page that
actually answers it, with a phrase from the answer and a note on how that phrase was checked
(`evals/relevance.jsonl`), and the pool of results for every question is frozen on disk (`evals/pool/`).
The instrument then re-ranks that frozen pool with the checkout's own `engine.rank`.

It is offline, takes about a second, needs no key, and returns the same number every time. The table
below is that committed pool (`evals/pool`, frozen 2026-12-16 00:24) and reproduces with `make relevance`;
a fresh capture into a different directory gives different numbers, which is why the pool is named.
Two numbers come out of it and they fail in different places:

| measure | committed pool, frozen 2026-12-16 00:24 | what it grades |
|---|---|---|
| answer in the pool | **11/17** | the readers, and the query they were sent |
| answer in the shown top 1 | 6/17 | the ranker |
| answer in the shown top 3 | 10/17 | the ranker |
| answer in the shown top 5 | 10/17 | the ranker |
| MRR (gold in pool) | 0.727 | ordering, among the cases the readers found |
| nDCG@5 (gold in pool) | 0.604 | ordering with graded labels |

### How the documentation boost was chosen

The rule that a project's own documentation page outranks a thread mentioning the same words is two
constants in `sourcerouter.trust`: `DOCS_BOOST` (how much a docs page gains) and `DOCS_COVERAGE` (how much
of the question it must cover first). They shipped at 0.18 and 0.40 as a guess, and the guess cost 0.010
nDCG@5 on the committed pool while helping on a fresher capture. That is a trade, not an improvement, so the
values were swept instead of argued about: `evals/sweep_docs.py` runs the instrument over every combination
against both pools, offline and in about five seconds.

| | committed nDCG@5 | committed MRR | committed top 1 | fresh nDCG@5 | fresh MRR | fresh top 1 |
|---|---|---|---|---|---|---|
| no boost (baseline) | 0.602 | 0.682 | 5/17 | 0.386 | 0.423 | 3/17 |
| 0.18, what shipped first | 0.592 | 0.682 | 5/17 | 0.477 | 0.488 | 4/17 |
| **0.14, shipped now** | **0.604** | **0.727** | **6/17** | **0.487** | **0.524** | **5/17** |

0.14 beats the baseline on every measure on both pools, and beats the old 0.18 on every measure on both.
One runner-up is worth naming rather than hiding: 0.10 scores 0.606 on the committed pool, slightly above
0.14, but leaves MRR at the baseline 0.682 and is much weaker on the fresh capture (0.435 against 0.487), so
it moves one number without fixing the ordering. The coverage floor made no difference anywhere between 0.30
and 0.60 on these pools; it stays at 0.40 only as a guard against boosting a docs page that shares almost
nothing with the question.

Reproduce with `python3 evals/sweep_docs.py --pool <a capture>`; the script prints every combination and says
plainly when no value is non-regressive, instead of quoting the pool that flattered it.

Read them together. Six of the seventeen answers never reach the pool at all, and no ranker can show
what the readers did not bring back: that is a routing and query problem, not a scoring one. Two more
are in the pool and never make the shown list.

```bash
make relevance                        # this checkout, against the frozen pool, no network
make relevance-capture                # re-freeze the pool from the live sources (network)
SRC=/path/to/old/src make relevance-baseline   # the same instrument against an older checkout
```

What keeps the number honest, and what it cannot do:

- The pool is a snapshot of what the sources returned on the capture date. It says nothing about
tomorrow; re-capture and re-label rather than trusting an old pool.
- The labels are one person's judgment about which page answers the question, written down with the
phrase that was checked and how. They are open to disagreement, and two questions are deliberately
absent: q19 and q20 are unanswerable by design, and q06 was left out because no page in its pool states
a Python answer.
- The on-topic labels for the three vague questions are a judgment too, and a coarse one: a page about
Python performance that does not happen to fix this person's script still counts as on topic.
- It cannot credit a better answer that no source returned, and it does not grade the written answer
that a calling model produces from the evidence. Those are different instruments.

`demos/eval.py` is the older live smoke test (15 questions, "did 3+ results come from 2+ source
types"), kept because it is cheap and it still catches a source going dark.

## What this does not do

Written 15 December 2026, by the tool's own author, about the version at this commit.

- **It does not understand the question.** Relevance is term matching against the words the question
  keeps. A result that shares those words and is not about the question will rank too high, and one that
  answers it in different words will rank low. I tried BM25 over title and body, with phrase and
  proximity bonuses and a penalty for titles that repeat the question, on the same instruments the same
  night: on six graded questions it changed one for the better and one for the worse, mean score 1.67
  either way, so it is not in the code.
- **The eval number is the weakest claim here.** It is twenty questions I wrote myself, graded on
  routing, answerability, source type and terms - not on whether the answer is right - and it is measured
  against live sources whose availability changes hourly (Stack Overflow's anonymous quota is 300 a day;
  DuckDuckGo throttles). It will decay. The number to trust is the before/after on the same day, not the
  absolute figure.
- **The disagreement flag is a hint, not a verdict.** The heuristic matches opposition words about a
  shared topic and fires rarely; the model path is better and can still be wrong in both directions. The
  report says which path produced each flag for exactly that reason.
- **Nothing here is a substitute for reading the source.** Every item is a title, a url and a snippet
  with a score. The tool will not tell you a library is safe, a version is compatible, or an answer is
  correct; it tells you where to look and why that result scored what it did.
- **The optional model layer has not been shown to help.** Two instruments now agree: it changes no
  pass/fail result, and it changed no quality score on nine questions, at five times the latency. It is
  off by default and the code paths are honest about falling back, but "it helps" is not a claim this
  project can make yet.
- **Coverage is thin where the sources are hostile.** Reddit, X and Stack Overflow all refuse this
  project's own datacenter IP in one way or another; the readers fall back and say so rather than
  pretending, which means a cloud-hosted run sees less than a laptop does.
