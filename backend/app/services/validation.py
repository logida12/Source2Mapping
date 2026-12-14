from app.models.api import Job
from app.storage.store import store


def run_validation(job: Job) -> dict:
    """Check required columns. The test load itself is a stub: no rows are read or written."""
    nullable = {c.name: c.nullable or c.identity for c in job.spec.target_columns}
    missing = [m.target_column for m in job.spec.mappings
               if not nullable.get(m.target_column, True)
               and (m.status not in {"approved", "recommended"} or not m.expression)]
    checks = [
        {"id": "not_null", "name": "NOT NULL targets populated", "scope": "Target",
         "res": "Fail" if missing else "Pass",
         "detail": f"No approved rule for: {', '.join(missing)}." if missing
         else "Every NOT NULL target column has an approved rule."},
        {"id": "reconcile", "name": "Load and reconcile on a test copy", "scope": "Data",
         "res": "Skipped",
         "detail": "Simulated: the test load is not implemented yet, so no data was checked."},
    ]
    job.checks = checks
    store.save_job(job)
    return {"job_id": job.job_id, "source": f"{job.spec.source_table} (simulated, no data was read)",
            "target_table": job.spec.target_table, "rows_written": 0, "duration_s": 0,
            "simulated": True, "passed": not missing, "checks": checks}
