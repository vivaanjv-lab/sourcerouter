# answer quality: heuristic vs model

Rubric 0-3 (3 = the evidence contains the answer a reader could act on, 0 = off topic), graded by
`thinkingmachines/inkling-2-mini` while the re-ranker was `z-ai/glm-5.3-flash`, condition never named in the
prompt. Nine questions: q01-q06 (code and troubleshooting) and q08-q10 (opinion and comparison).

| condition | n | mean score | full marks | mean secs/question |
|---|---|---|---|---|
| heuristic | 9 | 2 | 3 | 2.9 |
| model | 9 | 2 | 3 | 15.8 |

| question | heuristic | model |
|---|---|---|
| q01 | 2 (2.2s) | 2 (15.4s) |
| q02 | 2 (1.7s) | 1 (14.1s) |
| q03 | 3 (5.7s) | 3 (14.3s) |
| q04 | 1 (1.1s) | 2 (17.6s) |
| q05 | 1 (1.1s) | 1 (11.4s) |
| q06 | 1 (1.6s) | 1 (11.8s) |
| q08 | 2 (4.5s) | 2 (13.5s) |
| q09 | 3 (3.3s) | 3 (24.7s) |
| q10 | 3 (4.5s) | 3 (19.4s) |

## Reading it

The model changed no score on any of the nine questions, and cost 12-15 s per question against
2-4 s. It is not earning its latency on this instrument yet. Two honest caveats: nine questions is a
small sample, and a small judge model is a coarse instrument - it cannot see the difference between
an answer that is present and one that is nearly present. What the numbers do support is the
decision to keep the model layer off by default.
