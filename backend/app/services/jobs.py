import uuid
from datetime import UTC, datetime
from threading import Lock

from app.agent import pipeline
from app.agent.inputs import PastMapping
from app.agent.joins import check_order, condition, join_sql, revise, undecided
from app.agent.sqlgen import render_insert, sql_problems
from app.models.accounts import User
from app.models.api import Job, ReviewRequest
from app.models.spec import Mapping, TableJoin
from app.services import samples
from app.storage.store import store

lock = Lock()   # one change to a job at a time, so the revision check and the save belong together
DECIDED, LOADED = {"approved", "rejected"}, {"approved", "recommended"}
DECISIONS = {"approve": "mapping.approved", "edit": "mapping.edited", "reject": "mapping.rejected"}


class NotFound(Exception):
    """There is no such job."""


class Conflict(Exception):
    """Someone else changed the job first."""


def start_job(inputs: dict, files: pipeline.JobFiles, user: User) -> Job:
    job = Job(job_id=f"job-{uuid.uuid4().hex[:8]}", status="running", inputs=inputs)
    files.library = [PastMapping(e.project, e.source_column, e.target_column, e.rule) for e in store.list_library()]
    job.draft = pipeline.run(files)
    job.spec = job.draft.model_copy(deep=True)
    job.status = "waiting_for_review"
    samples.add(job.job_id, job.spec, files.rows or pipeline.listed(files.source_sample), files.reference)
    store.save_job(job)
    store.log(user, "job.started", job, detail=f"{job.spec.summary.target_columns} target columns"
              + (f", {len(job.spec.source_tables)} source tables" if job.spec.joins else ""))
    return job


def fresh(job_id: str, revision: int | None) -> Job:
    """The job as saved now. Fails when its mappings changed after `revision`."""
    job = store.get_job(job_id)
    if not job or not job.spec:
        raise NotFound(job_id)
    if revision is not None and revision != job.revision:
        last = next((e.name for e in store.list_events(job_id, None, 50, accounts=False)
                     if e.action.startswith(("mapping.", "join."))), "Someone")
        raise Conflict(f"{last} changed this job while you had it open. The latest version is shown now, "
                       "so make your last change again.")
    return job


def _sign(before: list[Mapping], after: list[Mapping], user: User) -> list[tuple[str, str | None, str]]:
    """Put the user's name on the decisions they changed, and list those for the history."""
    now, events = datetime.now(UTC).isoformat(timespec="seconds"), []
    old = {m.target_column: m for m in before}
    for m in after:
        was = old[m.target_column]
        m.reviewed_by, m.reviewed_at = was.reviewed_by, was.reviewed_at   # never trust the browser's
        if all(getattr(m, k) == getattr(was, k)
               for k in ("status", "reviewer_decision", "expression", "reviewer_comment")):
            continue
        decided = m.status in {"approved", "rejected"}
        m.reviewed_by, m.reviewed_at = (user.name, now) if decided else (None, None)
        if not decided:
            events.append(("mapping.reopened", m.target_column, ""))
        elif m.status == "rejected":
            events.append((DECISIONS["reject"], m.target_column, m.reviewer_comment or ""))
        else:
            events.append((DECISIONS["edit" if m.reviewer_decision == "edit" else "approve"],
                           m.target_column, m.expression or ""))
    return events


def _sign_joins(job: Job, sent: list[TableJoin], user: User) -> tuple[list[TableJoin], list[tuple[str, str | None, str]]]:
    """The reviewer's joins, checked and measured again, with their name on the ones they changed."""
    spec, before = job.draft, {j.alias: j for j in job.joins or job.draft.joins}
    if [j.alias for j in sent] != [j.alias for j in spec.joins]:
        raise ValueError("The joins do not match this job's source tables")
    now, events, out = datetime.now(UTC).isoformat(timespec="seconds"), [], []
    held = samples.get(job.job_id)
    for draft, theirs in zip(spec.joins, sent, strict=True):
        was = before[draft.alias]
        if theirs.status == was.status and (theirs.choices() == was.choices() or theirs.status not in DECIDED):
            out.append(was)
            continue
        j = revise(draft, theirs, spec, held.columns if held else {})
        if j.status in DECIDED:
            j.reviewed_by, j.reviewed_at = user.name, now
        j.on = condition(j, spec) if j.keys else ""
        out.append(j)
        action = {"approved": "join.edited" if j.reviewer_decision == "edit" else "join.approved",
                  "rejected": "join.rejected"}.get(j.status, "join.reopened")
        events.append((action, j.table, join_sql(j, spec) if j.status == "approved" else ""))
    check_order(out)
    return out, events


def apply_review(job_id: str, review: ReviewRequest, user: User) -> Job:
    with lock:
        job = fresh(job_id, review.revision)
        # Every review sends all decisions, so start from the draft: undone ones must not linger.
        job.spec = job.draft.model_copy(deep=True, update={"joins": job.joins or job.draft.joins})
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
        events = _sign(job.review or job.draft.mappings, job.spec.mappings, user)
        job.sql = render_insert(job.spec, review.include_recommended)
        job.problems = sql_problems(job.sql, job.spec.dialect)
        job.notes = [f"{m.target_column} is not loaded ({m.status})" for m in job.spec.mappings
                     if m.status in {"review", "gap", "rejected"}]
        job.status, job.checks, job.load = "done", None, None
        open_joins = undecided(job.spec.joins, [m for m in job.spec.mappings if m.status in LOADED])
        if open_joins:
            raise ValueError(f"Decide how to join {open_joins[0].table} first.")
        store.save_job(job)
    approved = sum(m.status == "approved" for m in job.spec.mappings)
    unsigned = sum(m.status == "recommended" for m in job.spec.mappings) if review.include_recommended else 0
    detail = f"{approved} approved columns" + (f" and {unsigned} nobody approved" if unsigned else "")
    store.log_many(user, [*events, ("sql.generated", None, detail)], job)
    return job


def save_review(job_id: str, mappings: list[Mapping], revision: int | None, user: User,
                joins: list[TableJoin] | None = None) -> Job:
    """Keep work in progress, so a reviewer can stop and come back. The SQL is out of date after a change."""
    with lock:
        job = fresh(job_id, revision)
        if [m.target_column for m in mappings] != [m.target_column for m in job.draft.mappings]:
            raise ValueError("The mappings do not match this job's target columns")
        joined, events = _sign_joins(job, joins, user) if joins is not None else (job.joins, [])
        events += _sign(job.review or job.draft.mappings, mappings, user)
        job.joins = joined
        job.review, job.status = mappings, "waiting_for_review"
        job.revision += 1
        job.sql, job.problems, job.notes, job.checks, job.load = None, [], [], None, None
        store.save_job(job)
    store.log_many(user, events, job)
    return job
