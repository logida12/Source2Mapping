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


class SourceTable(BaseModel):
    name: str
    alias: str  # src for the main table
    rows: int = 0  # sample rows
    why: str = ""  # why this is the main table


class JoinKey(BaseModel):
    """Two columns that must be equal, named as in source_profile. `right` is in the joined table."""
    left: str
    right: str
    trim: bool = False  # set by the server when spaces keep the values apart


class JoinOption(BaseModel):
    keys: list[JoinKey]
    score: int


class TableJoin(BaseModel):
    table: str
    alias: str
    keys: list[JoinKey] = []  # empty when the agent found none
    kind: Literal["left", "inner"] = "left"  # keep every row, or only those with a match
    latest_by: str | None = None  # when several rows match, use the one with the highest value here
    where: str | None = None  # only join rows that pass this condition
    confidence: int = Field(default=0, ge=0, le=100)
    status: Status
    declared: bool = False  # the schema has this foreign key
    match_pct: float | None = None  # sample rows that find a match; None when not measured
    max_rows: int | None = None  # most rows that share a key
    rationale: str = ""
    warnings: list[str] = []
    alternatives: list[JoinOption] = []
    on: str = ""  # the condition as SQL, for display and export
    reviewer_decision: str | None = None
    reviewed_by: str | None = None
    reviewed_at: str | None = None

    def choices(self) -> tuple:
        return [(k.left, k.right) for k in self.keys], self.kind, self.latest_by, self.where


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
    source_profile: dict[str, ColumnProfile] = {}  # columns of joined tables are named alias.COLUMN
    source_tables: list[SourceTable] = []  # main table first; empty in jobs made before joins existed
    joins: list[TableJoin] = []

    def tables(self) -> list[SourceTable]:
        return self.source_tables or [SourceTable(name=self.source_table, alias="src", rows=self.rows_profiled)]

    def aliases(self) -> set[str]:
        return {t.alias for t in self.tables()}
