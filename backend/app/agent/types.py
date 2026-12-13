"""Type compatibility between source and target columns (the data_fit signal)."""
import re

DATE_PATTERNS = {"yyyyMMdd", "yyyy-MM-dd", "MM/dd/yyyy", "dd/MM/yyyy", "timestamp"}
NUMBER_PATTERNS = {"decimal", "number with commas"}
UNKNOWN_FIT = 0.6  # text that may or may not convert: there are no sample rows to tell


def family(data_type: str) -> str:
    t = data_type.upper()
    if re.match(r"N?(VAR)?CHAR|STRING|TEXT|CLOB", t):
        return "string"
    if re.match(r"DECIMAL|NUMERIC|NUMBER|FLOAT|DOUBLE|REAL|MONEY", t):
        return "decimal"
    if re.match(r"(BIG|SMALL|TINY|MEDIUM)?INT(EGER)?\b|(BIG|SMALL)?SERIAL", t):
        return "integer"
    if t.startswith("BOOL") or t == "BIT":
        return "boolean"
    if t.startswith(("TIMESTAMP", "DATETIME")):
        return "timestamp"
    if t.startswith("DATE"):
        return "date"
    return "other"


def length(data_type: str) -> int | None:
    """n in VARCHAR(n); None when the type has no limit."""
    m = re.search(r"\((\d+)\)", data_type)
    return int(m[1]) if m and family(data_type) == "string" else None


def precision(data_type: str) -> tuple[int, int] | None:
    """(digits, scale) of a decimal type. DECIMAL with no size holds whole numbers of 10 digits."""
    if not re.match(r"DECIMAL|NUMERIC|NUMBER", data_type.upper()):
        return None
    m = re.search(r"\((\d+)(?:\s*,\s*(\d+))?\)", data_type)
    return (int(m[1]), int(m[2] or 0)) if m else (10, 0)


def data_fit(source_type: str, target_type: str, dominant_pattern: str | None,
             profiled: bool = True) -> float:
    """0 to 1: can values of the source type and pattern be stored in the target type?"""
    s, t = family(source_type), family(target_type)
    if s == t:
        return 1.0
    if t == "string":
        return 0.9
    if t == "other" or s == "other":
        return 0.3
    if s == "string" and not profiled:
        return UNKNOWN_FIT
    p = dominant_pattern or ""
    if s in {"string", "integer"}:
        if t in {"date", "timestamp"}:
            return 1.0 if p in DATE_PATTERNS else 0.0
        if t == "boolean":
            return 1.0 if p in {"yes/no", "0/1"} else 0.0
    if s == "string":
        if t == "decimal":
            return 1.0 if p in NUMBER_PATTERNS or p.startswith("digits") or p == "0/1" else 0.0
        if t == "integer":
            return 1.0 if p.startswith("digits") or p == "0/1" else 0.0
    return {("integer", "decimal"): 1.0, ("decimal", "integer"): 0.6,
            ("date", "timestamp"): 0.9, ("timestamp", "date"): 0.9}.get((s, t), 0.0)
