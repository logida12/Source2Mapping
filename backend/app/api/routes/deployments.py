from fastapi import APIRouter, HTTPException

from app.models.api import DeploymentRequest
from app.services import auth
from app.services.deploy import deploy
from app.storage.store import store

router = APIRouter()


@router.post("")
def create_deployment(req: DeploymentRequest, user: auth.Releaser) -> dict:
    job = store.get_job(req.job_id)
    if not job or not job.spec:
        raise HTTPException(404, "Job not found")
    try:
        run = deploy(job, req.env, {r["env"] for r in store.list_runs(req.job_id) if r["passed"]}, user)
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    store.add_run(req.job_id, run)
    store.log(user, "job.deployed", job, target=req.env, detail="Simulated, no data loaded" if run["simulated"] else "")
    return run
