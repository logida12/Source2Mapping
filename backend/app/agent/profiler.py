"""Profile sample rows of a source table: nulls, distinctness, patterns, PII class."""
import re
from collections import Counter

from app.models.spec import ColumnProfile, Pattern

PATTERNS = [
    ("placeholder 00000000", re.compile(r"^0{8}$")),
    ("yyyyMMdd", re.compile(r"^(19|20)\d{2}(0[1-9]|1[0-2])(0[1-9]|[12]\d|3[01])$")),
    ("timestamp", re.compile(r"^\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}(:\d{2})?")),
    ("email", re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")),
    ("decimal", re.compile(r"^-?\d+\.\d+$")),
    ("letter + digits", re.compile(r"^[A-Za-z]+\d+$")),
    ("short code", re.compile(r"^[A-Za-z]{1,6}$")),
]
PII_NAMES = {"SSN": "PII", "EMAIL": "PII", "PHONE": "PII", "DOB": "Personal", "NAME": "Personal"}


def classify(value: str) -> str:
    v = value.strip()
    if v.isdigit():
        return f"digits ({len(v)})" if len(v) != 8 else "yyyyMMdd"
    for name, rx in PATTERNS:
        if rx.match(v):
            return name
    return "text"


def pii_class(column: str) -> str | None:
    up = column.upper()
    for key, cls in PII_NAMES.items():
        if key in up or (key == "NAME" and up in {"FNAME", "LNAME"}):
            return cls
    return None


def profile_column(column: str, data_type: str, values: list[str | None]) -> ColumnProfile:
    n = len(values) or 1
    present = [v for v in values if v not in (None, "")]
    counts = Counter(classify(v) for v in present)
    distinct = set(present)
    return ColumnProfile(
        data_type=data_type,
        rows_profiled=len(values),
        null_pct=round(100 * (n - len(present)) / n, 1),
        distinct_pct=round(100 * len(distinct) / n, 1),
        patterns=[Pattern(pattern=p, pct=round(100 * c / max(len(present), 1), 1))
                  for p, c in counts.most_common()],
        max_length=max((len(v) for v in present), default=None),
        pii_class=pii_class(column),
        min=min(present) if present else None,
        max=max(present) if present else None,
        distinct_codes=sorted(distinct) if 0 < len(distinct) <= 25 else None,
    )
