# Architecture

```
Angular UI ──/v1──▶ FastAPI ──▶ Agent pipeline ──▶ Spec (JSON)
                         │         profile → match → rules → score
                         ├──▶ Review (human)  ──▶ SQL generator (per dialect)
                         ├──▶ Validation run (test load + reconcile)
                         └──▶ Deployment (DEV / TEST / PROD, PROD needs approver)
Knowledge Library: approved mappings, fed back as "history" evidence.
```

## Confidence

Each candidate source column gets four signals in [0, 1]:

| Signal   | What it measures                                        |
|----------|---------------------------------------------------------|
| name     | Column names after expanding abbreviations (FNAME → FIRST NAME) |
| meaning  | Overlap of column descriptions (LLM/embeddings optional) |
| data_fit | Type and profiled-pattern compatibility                 |
| history  | Same mapping approved in an earlier project             |

`total` is a weighted blend. Mappings at or above the threshold (default 95)
are `recommended`; below it, `review`; with no viable source, `gap`.
PII columns are always `review` and masked.
