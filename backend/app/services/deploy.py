import uuid
from datetime import UTC, datetime

from app.models.api import DeploymentRequest

ENVIRONMENTS = [
    {"name": "DEV", "configured": True, "needs_approver": False},
    {"name": "TEST", "configured": True, "needs_approver": False},
    {"name": "PROD", "configured": False, "needs_approver": True},
]


def deploy(req: DeploymentRequest, target_table: str) -> dict:
    """Stub: records a run but executes no SQL. The result says so wherever the UI shows it."""
    if req.env == "PROD" and not req.approved_by:
        raise ValueError("PROD deployments need an approver")
    return {
        "run_id": f"SIMULATED-{uuid.uuid4().hex[:6]}",
        "job_id": req.job_id,
        "env": req.env,
        "approved_by": req.approved_by,
        "target_table": f"{target_table} (simulated, no SQL was run)",
        "started_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "duration_s": 0,
        "rows_written": 0,
        "passed": True,
        "simulated": True,
        "checks": [{"name": "Load and reconcile", "res": "Skipped",
                    "detail": "Simulated: deployment is not connected to a database yet."}],
        "preview": {"columns": [], "rows": []},
    }
