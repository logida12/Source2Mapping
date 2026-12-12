from fastapi import APIRouter, HTTPException

from app.models.api import DeploymentRequest
from app.services.deploy import deploy
from app.storage.store import store

router = APIRouter()


@router.post("")
def create_deployment(req: DeploymentRequest) -> dict:
    if req.job_id not in store.jobs:
        raise HTTPException(404, "Job not found")
    try:
        run = deploy(req)
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    store.runs.insert(0, run)
    return run
