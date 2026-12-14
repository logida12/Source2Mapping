from fastapi import APIRouter, HTTPException

from app.models.api import Job, ReviewRequest, SaveReviewRequest
from app.models.spec import Spec
from app.services import jobs, validation
from app.storage.store import store

router = APIRouter()


def _job(job_id: str) -> Job:
    job = store.get_job(job_id)
    if not job or not job.spec:
        raise HTTPException(404, "Spec not found")
    return job


@router.get("/{job_id}")
def get_spec(job_id: str) -> Spec:
    return _job(job_id).spec


@router.put("/{job_id}/review", status_code=204)
def save_review(job_id: str, req: SaveReviewRequest) -> None:
    """Save the reviewer's work so far, without generating SQL."""
    try:
        jobs.save_review(_job(job_id), req.mappings)
    except ValueError as e:
        raise HTTPException(400, str(e)) from e


@router.post("/{job_id}/reviews")
def submit_review(job_id: str, review: ReviewRequest) -> dict:
    """Send decisions; the agent resumes and returns the load SQL."""
    job = jobs.apply_review(_job(job_id), review)
    return {"job_id": job.job_id, "status": job.status, "spec": job.spec, "sql": job.sql,
            "problems": job.problems, "notes": job.notes}


@router.post("/{job_id}/validation-runs")
def run_validation(job_id: str) -> dict:
    return validation.run_validation(_job(job_id))
