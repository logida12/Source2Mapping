import uuid

from app.agent import pipeline
from app.agent.inputs import PastMapping
from app.agent.sqlgen import render_insert, sql_problems
from app.models.api import Job, ReviewRequest
from app.models.spec import Mapping
from app.services import samples
from app.storage.store import store


def start_job(inputs: dict, files: pipeline.JobFiles) -> Job:
    job = Job(job_id=f"job-{uuid.uuid4().hex[:8]}", status="running", inputs=inputs)
    files.library = [PastMapping(e.project, e.source_column, e.target_column, e.rule) for e in store.list_library()]
    job.draft = pipeline.run(files)
    job.spec = job.draft.model_copy(deep=True)
    job.status = "waiting_for_review"
    samples.add(job.job_id, job.spec, files.source_sample, files.reference)
    store.save_job(job)
    return job


def apply_review(job: Job, review: ReviewRequest) -> Job:
    # Every review sends all decisions, so start from the draft: undone ones must not linger.
    job.spec = job.draft.model_copy(deep=True)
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
    job.status, job.checks, job.load = "done", None, None
    store.save_job(job)
    return job


def save_review(job: Job, mappings: list[Mapping]) -> None:
    """Keep work in progress, so a reviewer can stop and come back. The SQL is out of date after a change."""
    if [m.target_column for m in mappings] != [m.target_column for m in job.draft.mappings]:
        raise ValueError("The mappings do not match this job's target columns")
    job.review, job.status = mappings, "waiting_for_review"
    job.sql, job.problems, job.notes, job.checks, job.load = None, [], [], None, None
    store.save_job(job)
