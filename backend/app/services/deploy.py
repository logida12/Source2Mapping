import uuid
from datetime import UTC, datetime

from app.models.accounts import User
from app.models.api import Env, Job

ENVIRONMENTS = [
    {"name": "DEV", "configured": True, "needs_approver": False},
    {"name": "TEST", "configured": True, "needs_approver": False},
    {"name": "PROD", "configured": False, "needs_approver": True},
]


def deploy(job: Job, env: Env, done: set[str], user: User) -> dict:
    """Stub: records a run but executes no SQL. The result says so wherever the UI shows it.

    `done` holds the environments this job already runs in. The rules are checked here, not only in the UI.
    """
    if not next(e for e in ENVIRONMENTS if e["name"] == env)["configured"]:
        raise ValueError(f"{env} is not set up yet.")
    if not job.sql or job.problems:
        raise ValueError("Generate SQL without errors first.")
    if job.checks is None:
        raise ValueError("Run the checks first.")
    if any(c["res"] == "Fail" for c in job.checks):
        raise ValueError("Fix the failed checks first.")
    if env == "TEST" and "DEV" not in done:
        raise ValueError("Deploy to DEV first.")
    return {
        "run_id": f"SIMULATED-{uuid.uuid4().hex[:6]}",
        "job_id": job.job_id,
        "env": env,
        "approved_by": user.name,
        "target_table": f"{job.spec.target_table} (simulated, no SQL was run)",
        "started_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "duration_s": 0,
        "rows_written": 0,
        "passed": True,
        "simulated": True,
        "checks": [{"name": "Load and reconcile", "res": "Skipped",
                    "detail": "Simulated: deployment is not connected to a database yet."}],
        "preview": {"columns": [], "rows": []},
    }
