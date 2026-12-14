from typing import Literal

from pydantic import BaseModel

from app.models.spec import Mapping, Spec, TableJoin

Env = Literal["DEV", "TEST", "PROD"]


class LoadResult(BaseModel):
    """The last test load. Loaded rows are sent to the browser once and never saved."""
    tested: bool
    reason: str = ""  # why it was not tested
    needs: list[str] = []  # files that would let it run: source_sample, reference
    rows_read: int = 0
    rows_loaded: int = 0
    rows_rejected: int = 0
    rows_written: int = 0
    rows_filtered: int = 0  # left out on purpose, by a join that only keeps rows with a match
    duration_s: float = 0


class Job(BaseModel):
    job_id: str
    status: Literal["running", "waiting_for_review", "resumed", "done", "failed"]
    inputs: dict = {}
    spec: Spec | None = None
    draft: Spec | None = None  # the agent's spec, before any review
    review: list[Mapping] | None = None  # the mappings as the reviewer last left them
    joins: list[TableJoin] | None = None  # the joins as the reviewer last left them
    revision: int = 0  # goes up with each saved decision, so two reviewers cannot overwrite each other
    sql: str | None = None
    problems: list[str] = []
    notes: list[str] = []
    checks: list[dict] | None = None  # from the last validation run; None once a decision changes
    load: LoadResult | None = None  # the test load in that run


class JobSummary(BaseModel):
    job_id: str
    created_at: str
    updated_at: str
    source_table: str
    target_table: str
    joined: int  # source tables joined to the main one
    total: int
    to_review: int
    generated: bool  # the load SQL is written and matches the review
    checked: bool  # the checks have run on that SQL
    deployed: list[Env]
    simulated: bool  # at least one of those deployments ran no SQL


class SaveReviewRequest(BaseModel):
    mappings: list[Mapping]
    joins: list[TableJoin] | None = None  # leave out to keep the joins as they are
    revision: int | None = None  # the revision these changes are based on


class ReviewDecision(BaseModel):
    decision: Literal["approve", "edit", "reject"]
    expression: str | None = None
    comment: str | None = None


class ReviewRequest(BaseModel):
    decisions: dict[str, ReviewDecision]  # keyed by target column
    include_recommended: bool = True  # also load recommended rows nobody decided on
    revision: int | None = None  # refuse when the job has changed since


class DeploymentRequest(BaseModel):
    job_id: str
    env: Env
    mode: Literal["append", "replace"] | None = None  # needed when the target already has rows


class LibraryEntry(BaseModel):
    source_column: str
    target_column: str
    rule: str | None = None
    project: str


class LibraryAddRequest(BaseModel):
    entries: list[LibraryEntry]
