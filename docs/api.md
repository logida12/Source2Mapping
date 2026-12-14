# API (/v1)

| Method | Path | Purpose |
|---|---|---|
| GET  | /v1/connections | Named database connections (names only) |
| POST | /v1/mapping-jobs | Start a job: target schema plus source files or a connection (multipart) |
| GET  | /v1/mapping-jobs | Saved jobs with their progress, last changed first |
| GET  | /v1/mapping-jobs/{job_id} | A job with its spec, review so far, SQL, checks and runs |
| DELETE | /v1/mapping-jobs/{job_id} | Delete a job and its runs |
| POST | /v1/mapping-jobs/{job_id}/samples | Add sample rows or the lookup file again for the test load (multipart) |
| GET  | /v1/specs/{job_id} | The mapping spec |
| PUT  | /v1/specs/{job_id}/review | Save the review so far, without generating SQL |
| POST | /v1/specs/{job_id}/reviews | Send decisions; the agent resumes and returns the load SQL |
| POST | /v1/specs/{job_id}/validation-runs | Check the mapping and load the sample rows into an in-memory test table |
| GET  | /v1/environments | Deployment targets and whether each is configured |
| POST | /v1/deployments | Deploy to DEV, TEST or PROD (PROD needs an approver) |
| GET  | /v1/library | Saved mappings used as evidence |
| POST | /v1/library | Save approved mappings |

Multipart fields for `POST /v1/mapping-jobs`: `target_schema` (required),
`source_system`, then either `source_schema` + `source_sample` (files) or
`source_connection` + `source_table` (database, not available yet: returns 400), plus optional `history`,
`reference`, `reference_name`.

Interactive docs: http://127.0.0.1:8000/docs
