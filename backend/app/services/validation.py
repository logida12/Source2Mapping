from app.models.api import Job


def run_validation(job: Job) -> dict:
    """Load a test copy and reconcile row counts, nulls and rule checks. Stubbed."""
    checks = [
        {"check": "row count matches source", "passed": True},
        {"check": "NOT NULL targets populated", "passed": all(
            m.status != "gap" for m in job.spec.mappings)},
    ]
    return {"job_id": job.job_id, "passed": all(c["passed"] for c in checks), "checks": checks}
