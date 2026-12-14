"""Render approved mappings as load SQL for a dialect."""
import re

import sqlglot
from sqlglot.errors import SqlglotError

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
    joins = "\n".join(dict.fromkeys(j for m in usable for j in m.joins))
    return (f"INSERT INTO {spec.target_table} (\n  {cols}\n)\nSELECT\n  {exprs}\n"
            f"FROM {spec.source_table} src" + (f"\n{joins}" if joins else "") + ";\n")
