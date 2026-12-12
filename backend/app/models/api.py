from typing import Literal

from pydantic import BaseModel

from app.models.spec import Spec

Env = Literal["DEV", "TEST", "PROD"]


class Job(BaseModel):
    job_id: str
    status: Literal["running", "waiting_for_review", "resumed", "done", "failed"]
    inputs: dict = {}
    spec: Spec | None = None
    sql: str | None = None


class ReviewDecision(BaseModel):
    target_column: str
    decision: Literal["approved", "rejected", "edited"]
    expression: str | None = None
    comment: str | None = None


class ReviewRequest(BaseModel):
    decisions: list[ReviewDecision]
    reviewer: str | None = None


class DeploymentRequest(BaseModel):
    job_id: str
    env: Env
    approved_by: str | None = None


class LibraryEntry(BaseModel):
    source: str
    target: str
    rule: str | None = None
    project: str


class LibraryAddRequest(BaseModel):
    entries: list[LibraryEntry]
