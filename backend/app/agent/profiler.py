"""Profile sample rows of a source table: nulls, distinctness, patterns, PII class."""
import re
from collections import Counter

from app.agent.words import words
from app.models.spec import ColumnProfile, Pattern

YMD = r"(19|20)\d{2}-?(0[1-9]|1[0-2])-?(0[1-9]|[12]\d|3[01])"
PATTERNS = [
    ("placeholder 00000000", re.compile(r"^0{8}$")),
    ("yyyyMMdd", re.compile(rf"^(?!.*-){YMD}$")),
    ("yyyy-MM-dd", re.compile(rf"^(?=.*-.*-){YMD}$")),
    ("timestamp", re.compile(r"^\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}(:\d{2})?")),
    ("slash date", re.compile(r"^\d{1,2}/\d{1,2}/\d{4}$")),
    ("email", re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")),
    ("decimal", re.compile(r"^[-+]?\d*\.\d+$")),
    ("number with commas", re.compile(r"^[-+]?\d{1,3}(,\d{3})+(\.\d+)?$")),
    ("ssn", re.compile(r"^\d{3}-\d{2}-\d{4}$")),
    ("letter + digits", re.compile(r"^[A-Za-z]+\d+$")),
    ("short code", re.compile(r"^[A-Za-z]{1,6}$")),
]
FLAGS = {"Y", "N", "YES", "NO", "T", "F", "TRUE", "FALSE"}
PII = [{"SSN"}, {"EMAIL"}, {"PHONE"}, {"PASSPORT"}, {"TAX", "ID"}, {"NATIONAL", "ID"}, {"IBAN"},
       {"SOCIAL", "SECURITY"}, {"CARD", "NUMBER"}, {"LICENSE", "NUMBER"}]
PERSONAL = [{"BIRTH"}, {"FIRST", "NAME"}, {"LAST", "NAME"}, {"MIDDLE", "NAME"}, {"FULL", "NAME"},
            {"CUSTOMER", "NAME"}, {"EMPLOYEE", "NAME"}, {"CONTACT", "NAME"}, {"PATIENT", "NAME"},
            {"ADDRESS"}, {"STREET"}, {"SALARY"}, {"GENDER"}]


def classify(value: str) -> str:
    v = value.strip()
    for name, rx in PATTERNS:
        if rx.match(v):
            return name
    if v.lstrip("-+").isdigit():
        return f"digits ({len(v.lstrip('-+'))})"
    return "text"


def pii_class(column: str, values: list[str] | None = None) -> str | None:
    """PII is always masked; Personal is only flagged."""
    w = set(words(column))
    if any(k <= w for k in PII):
        return "PII"
    seen = [classify(v) for v in (values or [])[:200]]
    if seen and sum(p in {"email", "ssn"} for p in seen) >= 0.8 * len(seen):
        return "PII"
    return "Personal" if any(k <= w for k in PERSONAL) else None


def _patterns(present: list[str]) -> Counter:
    counts = Counter(classify(v) for v in present)
    digits = {p: n for p, n in counts.items() if p.startswith("digits")}
    if len(digits) > 1:   # 3 to 5 digits is one pattern, not three
        for p in digits:
            del counts[p]
        sizes = [int(p[8:-1]) for p in digits]
        counts[f"digits ({min(sizes)}-{max(sizes)})"] = sum(digits.values())
    if "slash date" in counts:   # most values decide, so one bad date does not change the rest
        day_first, month_first = _day_order(present)
        counts["dd/MM/yyyy" if day_first > month_first else "MM/dd/yyyy"] = counts.pop("slash date")
    distinct = {v.strip().upper() for v in present}
    if distinct and distinct <= FLAGS:
        return Counter({"yes/no": len(present)})
    if distinct == {"0", "1"}:
        return Counter({"0/1": len(present)})
    return counts


def _day_order(values: list[str]) -> tuple[int, int]:
    """How many slash dates can only be day first, and only month first. A part above 12 must be the day."""
    parts = [[int(x) for x in v.strip().split("/")[:2]] for v in values if classify(v) == "slash date"]
    return sum(a > 12 >= b for a, b in parts), sum(b > 12 >= a for a, b in parts)


def fits_day_order(value: str, pattern: str) -> bool:
    """False for a slash date whose month is above 12 when read as `pattern`."""
    a, b = (int(x) for x in value.strip().split("/")[:2])
    return (b if pattern == "dd/MM/yyyy" else a) <= 12


def unclear_day_order(values: list[str]) -> bool:
    """True when every 03/04/2025 style value could be read either way, or the values disagree."""
    day_first, month_first = _day_order(values)
    return any(classify(v) == "slash date" for v in values) and bool(day_first) == bool(month_first)


def profile_column(column: str, data_type: str, values: list[str | None]) -> ColumnProfile:
    n = len(values) or 1
    present = [v for v in values if v is not None and v.strip()]
    distinct = {v.strip() for v in present}
    cls = pii_class(column, present)
    show = present and not cls   # never put personal values in the spec
    return ColumnProfile(
        data_type=data_type,
        rows_profiled=len(values),
        null_pct=round(100 * (len(values) - len(present)) / n, 1),
        distinct_pct=round(100 * len(distinct) / n, 1),
        patterns=[Pattern(pattern=p, pct=round(100 * c / len(present), 1))
                  for p, c in _patterns(present).most_common(6)],
        max_length=max((len(v.strip()) for v in present), default=None),
        pii_class=cls,
        min=min(distinct) if show else None,
        max=max(distinct) if show else None,
        distinct_codes=sorted(distinct) if show and len(distinct) <= 25 else None,
    )
