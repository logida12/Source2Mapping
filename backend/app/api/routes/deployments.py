from fastapi import APIRouter, HTTPException

from app.models.api import DeploymentRequest
from app.services.deploy import deploy
from app.storage.store import store

router = APIRouter()


@router.post("")
def create_deployment(req: DeploymentRequest) -> dict:
    job = store.get_job(req.job_id)
    if not job or not job.spec:
        raise HTTPException(404, "Job not found")
    try:
        run = deploy(req, job.spec.target_table)
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    store.add_run(req.job_id, run)
    return run
