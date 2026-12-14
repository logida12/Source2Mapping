# Architecture

```
Angular UI ──/v1──▶ FastAPI ──▶ Agent pipeline ──▶ Spec (JSON)
                         │         profile → join → match → rules → score
                         ├──▶ Review (human)  ──▶ SQL generator (per dialect)
                         ├──▶ Validation run (test load + reconcile)
                         └──▶ Deployment (DEV / TEST, needs passing checks): staging table → checks → one INSERT
Knowledge Library: approved mappings, fed back as "history" evidence.
```

## Joins

`agent/joins.py` picks the main table, then links the others to it, directly or through another table. Evidence is
a declared foreign key, similar column names, and how many sample values match. A join is `recommended` only when
the evidence is strong and each key has one row; anything else goes to `review`. A reviewer's change is
measured again on the server.

## Confidence

Each candidate source column gets four signals in [0, 1]:

| Signal   | What it measures                                        |
|----------|---------------------------------------------------------|
| name     | Column names after expanding abbreviations (FNAME → FIRST NAME). Words most columns share count less |
| meaning  | Word overlap of column descriptions; left out when either is missing |
| data_fit | Type and profiled-pattern compatibility                 |
| history  | Same mapping approved in an earlier project (a bonus; no penalty without it) |

`total` is a weighted blend. Mappings at or above the threshold (default 95)
are `recommended`; below it, or with any warning, `review`; with no viable source, `gap`.
PII columns are always `review` and masked.
