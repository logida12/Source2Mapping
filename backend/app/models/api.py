from typing import Literal

from pydantic import BaseModel, Field

from app.models.spec import Spec

Env = Literal["DEV", "TEST", "PROD"]


class Job(BaseModel):
    job_id: str
    status: Literal["running", "waiting_for_review", "resumed", "done", "failed"]
    inputs: dict = {}
    spec: Spec | None = None
    draft: Spec | None = Field(None, exclude=True)  # the agent's spec, before any review
    sql: str | None = None
    problems: list[str] = []
    notes: list[str] = []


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
