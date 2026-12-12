from datetime import UTC, datetime

from app.models.api import DeploymentRequest

ENVIRONMENTS = [
    {"name": "DEV", "configured": True, "needs_approver": False},
    {"name": "TEST", "configured": True, "needs_approver": False},
    {"name": "PROD", "configured": False, "needs_approver": True},
]


def deploy(req: DeploymentRequest) -> dict:
    if req.env == "PROD" and not req.approved_by:
        raise ValueError("PROD deployments need an approver")
    return {"job_id": req.job_id, "env": req.env, "approved_by": req.approved_by,
            "started_at": datetime.now(UTC).isoformat(timespec="seconds"),
            "passed": True}
