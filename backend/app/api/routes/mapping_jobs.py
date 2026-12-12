from fastapi import APIRouter, Form, HTTPException, UploadFile

from app.models.api import Job
from app.services import jobs
from app.storage.store import store

router = APIRouter()


@router.post("")
async def start_mapping_job(
    target_schema: UploadFile,
    source_system: str | None = Form(None),
    source_schema: UploadFile | None = None,
    source_sample: UploadFile | None = None,
    source_connection: str | None = Form(None),
    source_table: str | None = Form(None),
    history: UploadFile | None = None,
    reference: UploadFile | None = None,
    reference_name: str | None = Form(None),
) -> dict:
    """Start a job: target schema plus source files or a connection."""
    inputs = {k: v for k, v in {
        "target_schema": target_schema.filename,
        "source_system": source_system,
        "source_schema": source_schema and source_schema.filename,
        "source_sample": source_sample and source_sample.filename,
        "source_connection": source_connection,
        "source_table": source_table,
        "history": history and history.filename,
        "reference": reference and reference.filename,
        "reference_name": reference_name,
    }.items() if v}
    job = jobs.start_job(inputs)
    return {"job_id": job.job_id, "status": job.status, "inputs": inputs, "spec": job.spec}


@router.get("/{job_id}")
def get_job(job_id: str) -> Job:
    job = store.jobs.get(job_id)
    if not job:
        raise HTTPException(404, "Job not found")
    return job
