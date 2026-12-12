"""Type compatibility between source and target columns (the data_fit signal)."""
import re


def family(data_type: str) -> str:
    t = data_type.upper()
    if re.match(r"(VAR)?CHAR|STRING|TEXT", t):
        return "string"
    if re.match(r"DECIMAL|NUMERIC|NUMBER|FLOAT|DOUBLE", t):
        return "decimal"
    if re.match(r"BIGINT|INT|SMALLINT|TINYINT", t):
        return "integer"
    if t.startswith("TIMESTAMP"):
        return "timestamp"
    if t.startswith("DATE"):
        return "date"
    return "other"


def data_fit(source_type: str, target_type: str, dominant_pattern: str | None) -> float:
    s, t = family(source_type), family(target_type)
    if s == t:
        return 1.0
    if s == "string" and dominant_pattern:
        if t == "date" and dominant_pattern in {"yyyyMMdd", "timestamp"}:
            return 1.0
        if t == "decimal" and dominant_pattern == "decimal":
            return 1.0
        if t == "integer" and dominant_pattern.startswith("digits"):
            return 1.0
    return 0.0
