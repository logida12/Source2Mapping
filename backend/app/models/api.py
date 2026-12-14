from typing import Literal

from pydantic import BaseModel

from app.models.spec import Mapping, Spec

Env = Literal["DEV", "TEST", "PROD"]


class Job(BaseModel):
    job_id: str
    status: Literal["running", "waiting_for_review", "resumed", "done", "failed"]
    inputs: dict = {}
    spec: Spec | None = None
    draft: Spec | None = None  # the agent's spec, before any review
    review: list[Mapping] | None = None  # the mappings as the reviewer last left them
    sql: str | None = None
    problems: list[str] = []
    notes: list[str] = []
    checks: list[dict] | None = None  # from the last validation run; None once a decision changes


class JobSummary(BaseModel):
    job_id: str
    created_at: str
    updated_at: str
    source_table: str
    target_table: str
    total: int
    to_review: int
    generated: bool  # the load SQL is written and matches the review
    checked: bool  # the checks have run on that SQL
    deployed: list[Env]
    simulated: bool  # at least one of those deployments ran no SQL


class SaveReviewRequest(BaseModel):
    mappings: list[Mapping]


class ReviewDecision(BaseModel):
    decision: Literal["approve", "edit", "reject"]
    expression: str | None = None
    comment: str | None = None


class ReviewRequest(BaseModel):
    decisions: dict[str, ReviewDecision]  # keyed by target column
    include_recommended: bool = True  # also load recommended rows nobody decided on
    reviewer: str | None = None


class DeploymentRequest(BaseModel):
    job_id: str
    env: Env
    approved_by: str | None = None


class LibraryEntry(BaseModel):
    source_column: str
    target_column: str
    rule: str | None = None
    project: str


class LibraryAddRequest(BaseModel):
    entries: list[LibraryEntry]
