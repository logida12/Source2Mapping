"""Render approved mappings as load SQL for a dialect."""
import re

import sqlglot
from sqlglot.errors import SqlglotError

from app.agent.joins import join_sql, needed
from app.models.spec import Spec

DIALECTS = {"databricks", "snowflake", "postgres", "bigquery"}


def sql_problems(sql: str, dialect: str) -> list[str]:
    """Parse the SQL in its dialect; return syntax errors (empty when it parses)."""
    try:
        sqlglot.parse(sql, read=dialect)
    except SqlglotError as e:
        return [re.sub(r"\x1b\[\d*m", "", str(e))]   # sqlglot underlines the error for terminals
    return []


def render_insert(spec: Spec, include_recommended: bool = True) -> str:
    if spec.dialect not in DIALECTS:
        raise ValueError(f"Unsupported dialect: {spec.dialect}")
    statuses = {"approved", "recommended"} if include_recommended else {"approved"}
    usable = [m for m in spec.mappings
              if m.expression and m.status in statuses and m.rule_type != "generated"]
    cols = ",\n  ".join(m.target_column for m in usable)
    exprs = ",\n  ".join(f"{m.expression} AS {m.target_column}" for m in usable)
    tables = needed(spec.joins, usable)
    for j in tables:
        if j.status not in statuses or not j.keys:
            raise ValueError(f"{j.table} was not joined, but some columns need it. Join it, or change those columns."
                             if j.status == "rejected" else f"Decide how to join {j.table} first.")
    # Tables first: a lookup can use a code from one of them.
    joins = "\n".join(dict.fromkeys([*(join_sql(j, spec) for j in tables), *(j for m in usable for j in m.joins)]))
    return (f"INSERT INTO {spec.target_table} (\n  {cols}\n)\nSELECT\n  {exprs}\n"
            f"FROM {spec.source_table} src" + (f"\n{joins}" if joins else "") + ";\n")
