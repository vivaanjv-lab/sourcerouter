# eval: rerank (8 of the 20 cases, same cases as sub8-heuristic)

8/8 passed; heuristic on the same 8: 8/8

Mean time per question: rerank 16.3s, heuristic 2.4s

| id | result | failed checks | secs |
|---|---|---|---|
| q02 | PASS | - | 13.7 |
| q03 | PASS | - | 30.0 |
| q05 | PASS | - | 18.5 |
| q08 | PASS | - | 16.9 |
| q10 | PASS | - | 13.0 |
| q12 | PASS | - | 19.1 |
| q19 | PASS | - | 14.6 |
| q20 | PASS | - | 4.6 |

The model did not change any pass/fail result on these cases. That is the honest reading:
these checks (routing, answerability, source type, terms in the top five) are already satisfied by the
heuristic, so the set cannot show a relevance improvement. It can show a regression, and it did not.
