import uuid

from app.agent import pipeline
from app.agent.sqlgen import render_insert
from app.models.api import Job, ReviewRequest
from app.storage.store import store


def start_job(inputs: dict) -> Job:
    job = Job(job_id=f"job-{uuid.uuid4().hex[:8]}", status="running", inputs=inputs)
    job.spec = pipeline.run(inputs)
    job.status = "waiting_for_review"
    store.jobs[job.job_id] = job
    return job


def apply_review(job: Job, review: ReviewRequest) -> Job:
    by_col = {m.target_column: m for m in job.spec.mappings}
    for d in review.decisions:
        m = by_col.get(d.target_column)
        if not m:
            continue
        m.reviewer_decision, m.reviewer_comment = d.decision, d.comment
        if d.expression:
            m.expression = d.expression
        m.status = "rejected" if d.decision == "rejected" else "approved"
    job.sql = render_insert(job.spec)
    job.status = "done"
    return job
