from fastapi import APIRouter, Form, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool

from app.agent.inputs import MAX_TABLES, File, InputError
from app.agent.pipeline import JobFiles
from app.models.accounts import User
from app.models.api import Job, JobSummary
from app.services import auth, databricks, jobs, samples, source
from app.storage.store import store

router = APIRouter()
MAX_BYTES = 20 * 1024 * 1024
MAX_ALL = 3 * MAX_BYTES


async def _file(upload: UploadFile | None) -> File | None:
    if not upload or not upload.filename:
        return None
    data = await upload.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise HTTPException(413, f"{upload.filename} is larger than 20 MB.")
    return File(upload.filename, data)


async def _files(uploads: list[UploadFile] | None) -> list[File]:
    if len(uploads or []) > MAX_TABLES:
        raise HTTPException(400, f"Upload up to {MAX_TABLES} files.")
    out = [f for u in uploads or [] if (f := await _file(u))]
    if sum(len(f.data) for f in out) > MAX_ALL:
        raise HTTPException(413, "The files are larger than 60 MB together.")
    return out


@router.post("")
async def start_mapping_job(
    user: auth.Reviewer,
    target_schema: UploadFile | None = None,
    target_table: str | None = Form(None),
    source_system: str | None = Form(None),
    source_schema: list[UploadFile] | None = None,
    source_sample: list[UploadFile] | None = None,
    source_connection: str | None = Form(None),
    source_table: str | None = Form(None),
    source_tables: list[str] | None = Form(None),  # noqa: B008
    history: UploadFile | None = None,
    reference: UploadFile | None = None,
    reference_name: str | None = Form(None),
) -> dict:
    """Start a job: target schema plus a source schema, sample rows, or both.

    With several source tables (in one schema file or more), send one sample file per table. The agent joins them;
    `source_table` names the main one, whose rows become the target rows.

    With `source_connection`, the tables in `source_tables` (catalog.schema.table) are read from the database instead.
    `target_table` (schema.table) reads the target from the DEV catalog.
    """
    if not target_schema and not target_table:
        raise HTTPException(400, "Add a target schema, or choose a target table.")
    if source_connection not in {None, "", databricks.NAME}:
        raise HTTPException(400, "There is no such connection.")
    tables = [t for t in [*(source_tables or []), *([source_table] if source_table and not source_tables else [])] if t]
    inputs = {k: v for k, v in {
        "target_schema": target_schema and target_schema.filename,
        "target_table": target_table,
        "source_system": source_system,
        "source_schema": ", ".join(f.filename or "" for f in source_schema or []),
        "source_sample": ", ".join(f.filename or "" for f in source_sample or []),
        "source_connection": source_connection,
        "source_table": source_table,
        "source_tables": ", ".join(tables) if source_connection else None,
        "history": history and history.filename,
        "reference": reference and reference.filename,
        "reference_name": reference_name,
    }.items() if v}
    files = JobFiles(
        target_schema=await _file(target_schema), source_schema=await _files(source_schema),
        source_sample=await _files(source_sample), history=await _file(history),
        reference=await _file(reference), reference_name=reference_name,
        source_system=(source_system or "").strip() or None, source_table=source_table)
    read = (tables if source_connection else [], None if target_schema else target_table)
    try:
        job = await run_in_threadpool(_start, inputs, files, user, *read)
    except (InputError, databricks.DatabaseError) as e:
        raise HTTPException(400, str(e)) from e
    return {"job_id": job.job_id, "status": job.status, "inputs": inputs, "spec": job.spec}


def _start(inputs: dict, files: JobFiles, user: User, tables: list[str], target: str | None) -> Job:
    if tables or target or inputs.get("source_connection"):
        with databricks.Databricks() as db:
            if target:
                files.target_schema = source.target_table(db, target)
            if inputs.get("source_connection"):
                source.add_sources(db, files, tables)
    return jobs.start_job(inputs, files, user)


@router.get("")
def list_jobs() -> list[JobSummary]:
    """Saved jobs, last changed first."""
    return store.list_jobs()


@router.get("/{job_id}")
def get_job(job_id: str) -> dict:
    """Everything needed to carry on with a job, including its deployment runs."""
    job = store.get_job(job_id)
    if not job:
        raise HTTPException(404, "Job not found")
    return {**job.model_dump(), "runs": store.list_runs(job_id)}


@router.delete("/{job_id}", status_code=204)
def delete_job(job_id: str, user: auth.Releaser) -> None:
    job = store.get_job(job_id)
    if not job or not store.delete_job(job_id):
        raise HTTPException(404, "Job not found")
    samples.drop(job_id)
    store.log(user, "job.deleted", job)


@router.post("/{job_id}/samples", status_code=204)
async def add_samples(job_id: str, user: auth.Reviewer, source_sample: list[UploadFile] | None = None,
                      reference: UploadFile | None = None) -> None:
    """Add sample rows or the lookup file again, for the test load. They are kept in memory only."""
    job = store.get_job(job_id)
    if not job or not job.spec:
        raise HTTPException(404, "Job not found")
    rows, lookup = await _files(source_sample), await _file(reference)
    if not rows and not lookup:
        raise HTTPException(400, "Add sample rows or a lookup file.")
    try:
        await run_in_threadpool(samples.add, job_id, job.spec, rows, lookup)
    except InputError as e:
        raise HTTPException(400, str(e)) from e
    store.log(user, "samples.added", job, detail=", ".join(f.name for f in (*rows, lookup) if f))
