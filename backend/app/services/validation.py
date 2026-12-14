from app.models.api import Job, LoadResult
from app.services import samples, testload
from app.storage.store import store


def run_validation(job: Job) -> dict:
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
        result = testload.run(job, samples.get(job.job_id))
        checks += result.checks
        preview = result.preview
        job.load = LoadResult(tested=True, rows_read=result.rows_read, rows_loaded=result.rows_loaded,
                              rows_rejected=result.rows_rejected, rows_written=result.rows_written,
                              duration_s=result.duration_s)
    except testload.CannotTest as e:
        job.load = LoadResult(tested=False, reason=str(e), needs=e.needs)
        checks.append({"name": "Test load", "scope": "Data", "res": "Skipped", "detail": f"Not tested. {e}"})
    except testload.BrokenSql as e:
        job.load = LoadResult(tested=False, reason=str(e))
        checks.append({"name": "Test load", "scope": "Data", "res": "Fail", "detail": str(e)})
    job.checks = checks
    store.save_job(job)
    return {"job_id": job.job_id, "source": job.spec.source_table, "target_table": job.spec.target_table,
            "passed": all(c["res"] != "Fail" for c in checks), "checks": checks,
            "load": job.load, "preview": preview}
