# eval: baseline

13/20 questions passed (65%); model: off (heuristic only)

Per check: type 18/20, answerable 18/18, source 16/18, terms 16/18, refuses 0/2, says_why 2/2

| id | result | type | evidence | failed checks |
|---|---|---|---|---|
| q01 | PASS | troubleshoot | 8 | - |
| q02 | FAIL | code | 8 | terms: sandbox+playwright |
| q03 | FAIL | general | 8 | type: general (wanted opinion) |
| q04 | PASS | code | 8 | - |
| q05 | PASS | code | 8 | - |
| q06 | PASS | code | 8 | - |
| q07 | PASS | code | 7 | - |
| q08 | PASS | opinion | 8 | - |
| q09 | FAIL | opinion | 8 | terms: rust+go |
| q10 | PASS | opinion | 8 | - |
| q11 | PASS | code | 8 | - |
| q12 | FAIL | opinion | 8 | source: web (wanted one of stackoverflow,github,hn,reddit) |
| q13 | PASS | code | 8 | - |
| q14 | FAIL | general | 8 | type: general (wanted troubleshoot); source: hn,reddit (wanted one of stackoverflow,github) |
| q15 | PASS | opinion | 8 | - |
| q16 | PASS | code | 8 | - |
| q17 | PASS | code | 8 | - |
| q18 | PASS | code | 8 | - |
| q19 | FAIL | general | 4 | refuses: True |
| q20 | FAIL | general | 2 | refuses: True |
