import uuid

from app.agent import pipeline
from app.agent.sqlgen import render_insert, sql_problems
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
    for column, d in review.decisions.items():
        m = by_col.get(column)
        if not m:
            continue
        m.reviewer_decision, m.reviewer_comment = d.decision, d.comment
        if d.expression:
            m.expression = d.expression
            if m.rule_type == "business_rule_required":
                m.rule_type = "derived"
        m.status = "rejected" if d.decision == "reject" else "approved"
    job.sql = render_insert(job.spec, review.include_recommended)
    job.problems = sql_problems(job.sql, job.spec.dialect)
    job.notes = [f"{m.target_column} is not loaded ({m.status})" for m in job.spec.mappings
                 if m.status in {"review", "gap", "rejected"}]
    job.status = "done"
    return job
