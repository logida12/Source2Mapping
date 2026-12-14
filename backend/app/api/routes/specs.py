from collections.abc import Iterator
from contextlib import contextmanager

from fastapi import APIRouter, HTTPException

from app.models.api import Job, ReviewRequest, SaveReviewRequest
from app.models.spec import Spec
from app.services import auth, jobs, validation
from app.storage.store import store

router = APIRouter()


def _job(job_id: str) -> Job:
    job = store.get_job(job_id)
    if not job or not job.spec:
        raise HTTPException(404, "Spec not found")
    return job


@contextmanager
def _errors() -> Iterator[None]:
    try:
        yield
    except jobs.NotFound as e:
        raise HTTPException(404, "Spec not found") from e
    except jobs.Conflict as e:
        raise HTTPException(409, str(e)) from e
    except ValueError as e:
        raise HTTPException(400, str(e)) from e


@router.get("/{job_id}")
def get_spec(job_id: str) -> Spec:
    return _job(job_id).spec


@router.put("/{job_id}/review")
def save_review(job_id: str, req: SaveReviewRequest, user: auth.Reviewer) -> dict:
    """Save the reviewer's work so far, without generating SQL."""
    with _errors():
        job = jobs.save_review(job_id, req.mappings, req.revision, user, req.joins)
    return {"revision": job.revision, "joins": job.joins or job.draft.joins}


@router.post("/{job_id}/reviews")
def submit_review(job_id: str, review: ReviewRequest, user: auth.Reviewer) -> dict:
    """Send decisions; the agent resumes and returns the load SQL."""
    with _errors():
        job = jobs.apply_review(job_id, review, user)
    return {"job_id": job.job_id, "status": job.status, "spec": job.spec, "sql": job.sql,
            "problems": job.problems, "notes": job.notes}


@router.post("/{job_id}/validation-runs")
def run_validation(job_id: str, user: auth.Reviewer) -> dict:
    with _errors():
        return validation.run_validation(_job(job_id), user)
