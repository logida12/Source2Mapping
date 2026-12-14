"""Mapping spec schema (spec_version 0.1), as consumed by the frontend."""
from typing import Literal

from pydantic import BaseModel, Field

RuleType = Literal[
    "direct", "trim", "type_conversion", "masking", "lookup", "constant",
    "audit", "generated", "derived", "business_rule_required",
]
Status = Literal["recommended", "review", "gap", "approved", "rejected"]


class Alternative(BaseModel):
    source: str
    score: int
    why_not: str | None = None


class Signals(BaseModel):
    name: float | None = None
    meaning: float | None = None
    data_fit: float | None = None
    history: float | None = None
    total: float | None = None


class Mapping(BaseModel):
    target_column: str
    target_type: str
    source_columns: list[str] = []
    rule_type: RuleType
    expression: str | None = None
    business_rule: str
    confidence: int = Field(ge=0, le=100)
    status: Status
    rationale: str
    evidence: list[str] = []
    warnings: list[str] = []
    alternatives: list[Alternative] = []
    signals: Signals | dict = {}
    pii: bool = False
    joins: list[str] = []
    reviewer_decision: str | None = None
    reviewer_comment: str | None = None
    reviewed_by: str | None = None  # set by the server from the signed-in user
    reviewed_at: str | None = None


class TargetColumn(BaseModel):
    name: str
    data_type: str
    nullable: bool = True
    description: str = ""
    identity: bool = False


class Pattern(BaseModel):
    pattern: str
    pct: float


class ColumnProfile(BaseModel):
    data_type: str
    rows_profiled: int
    null_pct: float
    distinct_pct: float
    patterns: list[Pattern] = []
    max_length: int | None = None
    pii_class: str | None = None
    min: str | None = None
    max: str | None = None
    distinct_codes: list[str] | None = None


class Summary(BaseModel):
    target_columns: int
    recommended: int
    review: int
    gap: int
    unused_source_columns: int


class Spec(BaseModel):
    spec_version: str = "0.1"
    generated_at: str
    source_table: str
    target_table: str
    dialect: str
    threshold: int
    model: str | None = None
    rows_profiled: int
    summary: Summary
    mappings: list[Mapping]
    target_columns: list[TargetColumn]
    unused_source_columns: list[str] = []
    source_profile: dict[str, ColumnProfile] = {}
