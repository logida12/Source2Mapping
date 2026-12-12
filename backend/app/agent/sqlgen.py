"""Render approved mappings as load SQL for a dialect."""
from app.models.spec import Spec

DIALECTS = {"databricks", "snowflake", "postgres", "bigquery"}


def render_insert(spec: Spec) -> str:
    if spec.dialect not in DIALECTS:
        raise ValueError(f"Unsupported dialect: {spec.dialect}")
    usable = [m for m in spec.mappings
              if m.expression and m.status in {"approved", "recommended"} and m.rule_type != "generated"]
    cols = ",\n  ".join(m.target_column for m in usable)
    exprs = ",\n  ".join(f"{m.expression} AS {m.target_column}" for m in usable)
    joins = "\n".join(dict.fromkeys(j for m in usable for j in m.joins))
    return (f"INSERT INTO {spec.target_table} (\n  {cols}\n)\nSELECT\n  {exprs}\n"
            f"FROM {spec.source_table} src" + (f"\n{joins}" if joins else "") + ";\n")
