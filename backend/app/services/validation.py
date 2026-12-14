from app.agent.inputs import InputError
from app.models.accounts import User
from app.models.api import Job, LoadResult
from app.services import databricks, jobs, samples, source, testload
from app.storage.store import store


def _rows(job: Job) -> samples.Sample | None:
    """The sample rows. After a restart, those of a connected database are read again."""
    held = samples.get(job.job_id)
    if job.inputs.get("source_connection") and not (held and held.columns):
        try:
            with databricks.Databricks() as db:
                samples.add(job.job_id, job.spec, source.read_again(db, job.spec), None)
        except (databricks.DatabaseError, InputError) as e:
            raise testload.CannotTest(f"The sample rows could not be read. {e}") from e
    return samples.get(job.job_id)


def run_validation(job: Job, user: User) -> dict:
    """Check required columns, then load the sample rows into a test copy of the target."""
    nullable = {c.name: c.nullable or c.identity for c in job.spec.target_columns}
    missing = [m.target_column for m in job.spec.mappings
               if not nullable.get(m.target_column, True)
               and (m.status not in {"approved", "recommended"} or not m.expression)]
    checks = [
        {"id": "not_null", "name": "NOT NULL targets populated", "scope": "Target",
         "res": "Fail" if missing else "Pass",
         "detail": f"No approved rule for: {', '.join(missing)}." if missing
         else "Every NOT NULL target column has an approved rule."},
    ]
    preview = {"columns": [], "rows": []}
    try:
        result = testload.run(job, _rows(job))
        checks += result.checks
        preview = result.preview
        job.load = LoadResult(tested=True, rows_read=result.rows_read, rows_loaded=result.rows_loaded,
                              rows_rejected=result.rows_rejected, rows_written=result.rows_written,
                              rows_filtered=result.rows_filtered,
                              duration_s=result.duration_s)
    except testload.CannotTest as e:
        job.load = LoadResult(tested=False, reason=str(e), needs=e.needs)
        checks.append({"name": "Test load", "scope": "Data", "res": "Skipped", "detail": f"Not tested. {e}"})
    except testload.BrokenSql as e:
        job.load = LoadResult(tested=False, reason=str(e))
        checks.append({"name": "Test load", "scope": "Data", "res": "Fail", "detail": str(e)})
    with jobs.lock:
        now = jobs.fresh(job.job_id, job.revision)   # the load takes a while; do not undo a change made meanwhile
        if now.sql != job.sql:
            raise jobs.Conflict("The SQL changed while the checks ran. Run them again.")
        now.checks, now.load = checks, job.load
        store.save_job(now)
    failed = sum(c["res"] == "Fail" for c in checks)
    load = job.load
    loaded = f"{load.rows_loaded} of {load.rows_read} sample rows loaded" if load.tested else "load not tested"
    store.log(user, "checks.run", job, detail=f"{f'{failed} failed' if failed else 'Passed'}, {loaded}")
    return {"job_id": job.job_id, "source": job.spec.source_table, "target_table": job.spec.target_table,
            "passed": all(c["res"] != "Fail" for c in checks), "checks": checks,
            "load": job.load, "preview": preview}
