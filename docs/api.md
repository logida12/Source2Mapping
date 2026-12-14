# API (/v1)

Everything except `/v1/auth` needs a signed-in user: send the `rainai_session` cookie that
`/v1/auth/login` sets. Without it the answer is 401; with too low a role, 403. Roles, each
including the ones before: viewer, reviewer, releaser, admin. Reading needs viewer.

| Method | Path | Purpose | Role |
|---|---|---|---|
| GET  | /v1/auth/me | Signed-in user, and whether the first admin must still be created | none |
| POST | /v1/auth/setup | Create the first admin; works once | none |
| POST | /v1/auth/login | Sign in | none |
| POST | /v1/auth/logout | Sign out | none |
| POST | /v1/auth/password | Change your own password | signed in |
| GET  | /v1/connections | Database connections (names only), and what is missing from a half-finished setup | viewer |
| GET  | /v1/connections/{name}/tables | Tables to start a job from; `side=source` or `target` | reviewer |
| POST | /v1/mapping-jobs | Start a job: target schema plus source files or a connection (multipart) | reviewer |
| GET  | /v1/mapping-jobs | Saved jobs with their progress, last changed first | viewer |
| GET  | /v1/mapping-jobs/{job_id} | A job with its spec, review so far, SQL, checks and runs | viewer |
| DELETE | /v1/mapping-jobs/{job_id} | Delete a job and its runs | releaser |
| POST | /v1/mapping-jobs/{job_id}/samples | Add sample rows or the lookup file again for the test load (multipart) | reviewer |
| GET  | /v1/specs/{job_id} | The mapping spec | viewer |
| PUT  | /v1/specs/{job_id}/review | Save the review so far, without generating SQL | reviewer |
| POST | /v1/specs/{job_id}/reviews | Send decisions; the agent resumes and returns the load SQL | reviewer |
| POST | /v1/specs/{job_id}/validation-runs | Check the mapping and load the sample rows into an in-memory test table | reviewer |
| GET  | /v1/environments | Deployment targets and whether each is configured | viewer |
| POST | /v1/deployments | Deploy to DEV, then TEST; needs SQL and passing checks. Simulated unless Databricks is connected. PROD is not set up | releaser |
| GET  | /v1/library | Saved mappings used as evidence | viewer |
| POST | /v1/library | Save approved mappings | reviewer |
| GET  | /v1/history | Who did what, newest first (`job_id`, `before`, `limit`); account entries for admins only | viewer |
| GET  | /v1/users | Users | admin |
| POST | /v1/users | Add a user with a temporary password | admin |
| PATCH | /v1/users/{username} | Change name, role or access, or set a temporary password | admin |

Multipart fields for `POST /v1/mapping-jobs`: `target_schema` (file) or `target_table` (`schema.table` in the DEV
catalog), then either `source_schema` + `source_sample` (files) or `source_connection` + `source_tables`
(`catalog.schema.table`, can be repeated), plus optional `source_system`, `history`, `reference`, `reference_name`.

`source_schema` and `source_sample` can be repeated, for up to 12 source tables with one sample file each.
With files, `source_table` names the main table; leave it out to let the agent choose.
The same goes for `source_sample` in `POST …/samples`.

`PUT …/review` and `POST …/reviews` accept the `revision` your changes are based on, and answer 409
if someone else changed the job since. `PUT` also takes `joins`, and returns the new `revision` and `joins`.
The server checks and measures changed joins itself, so only `keys`, `kind`, `latest_by`, `where` and `status` are read.
`POST …/reviews` answers 400 while a join the SQL needs has status `review` or `gap`.

`POST /v1/deployments` takes `mode`: `append` or `replace`. Without it, a target that already has rows is left alone
and the answer is `{"existing_rows": n, "target_table": …}`. A load that fails its checks is a normal answer with
`passed: false`. The request stays open until the load is done.

Interactive docs: http://127.0.0.1:8000/docs
