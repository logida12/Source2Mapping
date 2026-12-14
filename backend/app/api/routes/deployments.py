from fastapi import APIRouter, HTTPException

from app.models.api import DeploymentRequest
from app.services import auth
from app.services.deploy import deploy
from app.storage.store import store

router = APIRouter()


@router.post("")
def create_deployment(req: DeploymentRequest, user: auth.Releaser) -> dict:
    """Load the target table of an environment. Answers `existing_rows` when `mode` is needed first."""
    job = store.get_job(req.job_id)
    if not job or not job.spec:
        raise HTTPException(404, "Job not found")
    try:
        run = deploy(job, req.env, store.list_runs(req.job_id), user, req.mode)
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    if "existing_rows" in run:
        return run   # nothing was loaded: the person has to say what happens to those rows
    why = next((c["detail"] for c in run["checks"] if c["res"] == "Fail"), "")
    did = "replaced all rows in" if req.mode == "replace" else "added to"
    store.log(user, "job.deployed" if run["passed"] else "job.deploy_failed", job, target=req.env,
              detail="Simulated, no data loaded" if run["simulated"] else why
              or f"{run['rows_written']:,} rows {did} {run['target_table']}")
    if store.get_job(req.job_id):   # it may have been deleted during a long load
        store.add_run(req.job_id, run)
    return run
