"""Choose the rule and SQL for a matched column, and warn about values that will not load.

SQL is written for Databricks and translated when the job uses another dialect.
The words "missing from", "lookup codes", "do not fit", "rounds", "overflows", "not numeric", "too short",
"order is unclear" and "No sample rows: check" in warnings are read by the UI's Validate page, so keep them.
"""
import re
from dataclasses import dataclass, field

import sqlglot
from sqlglot import exp

from app.agent.inputs import Column, Reference
from app.agent.matcher import name_score
from app.agent.profiler import FLAGS, classify, fits_day_order, unclear_day_order
from app.agent.types import DATE_PATTERNS, family, length, precision
from app.agent.words import words
from app.models.spec import ColumnProfile

PLACEHOLDER = "placeholder 00000000"
NOT_LOOKED_UP = {"CODE", "ID", "NUMBER", "KEY", "FLAG", "INDICATOR", "DATE", "TIMESTAMP"}


@dataclass
class Rule:
    rule_type: str
    expression: str | None
    business_rule: str
    warnings: list[str] = field(default_factory=list)
    joins: list[str] = field(default_factory=list)
    note: str = ""   # added to the rationale


def quote(name: str) -> str:
    """Quote a column name only when it needs it."""
    return name if re.fullmatch(r"[A-Za-z_]\w*", name) else exp.to_identifier(name, quoted=True).sql("databricks")


def literal(value: str) -> str:
    return exp.Literal.string(value).sql("databricks")


def translate(sql: str, dialect: str) -> str:
    return sql if dialect == "databricks" else sqlglot.transpile(sql, read="databricks", write=dialect)[0]


def pct(part: int, whole: int) -> str:
    share = 100 * part / max(whole, 1)
    return "under 0.1%" if 0 < share < .05 else f"{share:.1f}%"


def choose_rule(src: str, profile: ColumnProfile, target_type: str, values: list[str] | None = None,
                alias: str = "src") -> Rule:
    """`values` are the sampled values, empty ones left out. `alias` is the source table's name in the SQL."""
    values = values or []
    col, pats = f"{alias}.{quote(src)}", {p.pattern: p.pct for p in profile.patterns}
    s, t = family(profile.data_type), family(target_type)
    if profile.pii_class == "PII":
        return _mask(src, col, target_type)
    if t in {"date", "timestamp"} and s in {"string", "integer"}:
        return _to_date(col, s, pats, target_type, values)
    if t == "boolean" and s != "boolean":
        return _to_boolean(col, values)
    if t in {"decimal", "integer"} and s != t or (t == "decimal" and profile.data_type != target_type):
        return _to_number(col, s, pats, profile.data_type, target_type, values)
    if t != s:
        return Rule("type_conversion", f"CAST({col} AS {target_type})", f"Convert to {target_type}")
    if t == "string":
        return _text(src, col, profile, target_type, values)
    return Rule("direct", col, f"Copy {src} as is")


def _mask(src: str, col: str, target_type: str) -> Rule:
    w = set(words(src))
    if "EMAIL" in w:
        shown, rule = f"CONCAT(LEFT(TRIM({col}), 1), '***', SUBSTRING({col}, POSITION('@' IN {col})))", \
            "Mask the email: first letter and domain only"
    elif "SSN" in w or {"SOCIAL", "SECURITY"} <= w:
        shown, rule = f"CONCAT('***-**-', RIGHT({col}, 4))", "Mask to last 4 digits: ***-**-NNNN"
    else:
        shown, rule = f"CONCAT('***', RIGHT({col}, 4))", "Mask to last 4 characters"
    warnings = []
    size = length(target_type)
    if family(target_type) != "string":
        warnings.append(f"Masked values are text, so they do not fit {target_type}")
    elif "SSN" in w and size and size < 11:
        warnings.append(f"{target_type} is too short for the 11-character masked value")
    return Rule("masking", f"CASE WHEN {col} IS NULL OR TRIM({col}) = '' THEN NULL ELSE {shown} END",
                f"{rule}; empty values stay empty", warnings,
                note="Column is classed as PII, so the output is masked and a person must always review it.")


def _to_date(col: str, source: str, pats: dict[str, float], target_type: str, values: list[str]) -> Rule:
    fmt = next((p for p in pats if p in DATE_PATTERNS), None)
    if not fmt:
        return Rule("type_conversion", f"CAST({col} AS {target_type})", f"Convert to {target_type}",
                    ["No sample rows: check the date format before loading"])
    text = col if source == "string" else f"CAST({col} AS STRING)"
    is_date = family(target_type) == "date"
    if fmt == "timestamp" or (fmt == "yyyy-MM-dd" and is_date):
        expr = f"CAST({col} AS {target_type})"
    else:
        # M/d reads both 3/4/2025 and 03/04/2025.
        expr = f"{'TO_DATE' if is_date else 'TO_TIMESTAMP'}({text}, '{_format(fmt, values)}')"
    rule, warnings = f"Convert {fmt} text to a {'date' if is_date else 'timestamp'}", []
    if PLACEHOLDER in pats:
        expr = f"CASE WHEN {text} = '00000000' THEN NULL ELSE {expr} END"
        rule += f"; placeholder 00000000 ({pats[PLACEHOLDER]}% of rows) becomes NULL"
    good = {fmt, PLACEHOLDER}
    label = "slash date" if "/" in fmt else fmt
    bad = [v for v in values if classify(v) not in good | {label}
           or (classify(v) == "slash date" and not fits_day_order(v, fmt))]
    if bad:
        warnings.append(f"{pct(len(bad), len(values))} of values do not fit {fmt}")
    if "/" in fmt and unclear_day_order(values):
        warnings.append(f"Day and month order is unclear; {fmt} is assumed")
    return Rule("type_conversion", expr, rule, warnings)


def _format(fmt: str, values: list[str]) -> str:
    if "/" not in fmt or all(re.match(r"\s*\d\d/\d\d/", v) for v in values if "/" in v):
        return fmt
    return fmt.replace("MM", "M").replace("dd", "d")


def _to_boolean(col: str, values: list[str]) -> Rule:
    expr = (f"CASE WHEN UPPER(TRIM(CAST({col} AS STRING))) IN ('Y', 'YES', 'T', 'TRUE', '1') THEN TRUE "
            f"WHEN UPPER(TRIM(CAST({col} AS STRING))) IN ('N', 'NO', 'F', 'FALSE', '0') THEN FALSE END")
    bad = {v.strip() for v in values} - {v for f in FLAGS | {"0", "1"} for v in (f, f.lower(), f.title())}
    if not values:
        warnings = ["No sample rows: check that the values are yes/no or 0/1"]
    else:
        warnings = [f"{len(bad)} distinct values do not fit yes/no and become NULL"] if bad else []
    return Rule("type_conversion", expr, "Convert yes/no values to true or false", warnings)


def _to_number(col: str, source: str, pats: dict[str, float], source_type: str, target_type: str,
               values: list[str]) -> Rule:
    commas = "number with commas" in pats
    text = f"REPLACE({col}, ',', '')" if commas else col
    rule = Rule("type_conversion", f"CAST({text} AS {target_type})",
                f"Convert to {target_type}" + (" after removing commas" if commas else ""))
    if not values:
        if source == "string":
            rule.warnings.append("No sample rows: check that every value is a number")
        elif source == "decimal" and _narrower(source_type, target_type):
            rule.warnings.append(f"May lose data: {source_type} overflows or rounds in {target_type}")
        return rule
    parts = [re.fullmatch(r"[-+]?(\d*)(?:\.(\d+))?", v.strip().replace(",", "")) for v in values]
    bad = sum(p is None for p in parts)
    if bad:
        rule.warnings.append(f"{pct(bad, len(values))} of values are not numeric")
    whole = max((len(p[1].lstrip("0")) for p in parts if p), default=0)
    decimals = max((len((p[2] or "").rstrip("0")) for p in parts if p), default=0)
    size = precision(target_type) or ((19, 0) if family(target_type) == "integer" else None)
    if size:
        if decimals > size[1]:
            rule.warnings.append(f"Values have {decimals} decimals, so {target_type} rounds them")
        if whole > size[0] - size[1]:
            rule.warnings.append(f"The largest value has {whole} digits and overflows {target_type}")
    return rule


def _narrower(source_type: str, target_type: str) -> bool:
    a, b = precision(source_type), (19, 0) if family(target_type) == "integer" else precision(target_type)
    return bool(a and b) and (a[1] > b[1] or a[0] - a[1] > b[0] - b[1])


def _text(src: str, col: str, profile: ColumnProfile, target_type: str, values: list[str]) -> Rule:
    spaced = sum(v != v.strip() for v in values)
    if spaced:
        rule = Rule("trim", f"TRIM({col})", f"Trim spaces ({pct(spaced, len(values))} of values have them)")
    elif not values and profile.data_type.startswith("CHAR"):
        rule = Rule("trim", f"TRIM({col})", "Trim the spaces that pad CHAR values")
    else:
        rule = Rule("direct", col, f"Copy {src} as is")
    size = length(target_type)
    if size and values:
        long = sum(len(v.strip()) > size for v in values)
        if long:
            rule.warnings.append(f"{target_type} is too short for {pct(long, len(values))} of values")
    elif size and (length(profile.data_type) or size + 1) > size:
        rule.warnings.append(f"{target_type} may be too short for {profile.data_type}")
    return rule


def lookup_rule(src: Column, profile: ColumnProfile, target: Column, ref: Reference,
                values: list[str]) -> Rule | None:
    """Use the lookup when the source holds its codes and the target wants the value, not the code."""
    last = words(target.name)[-1:]
    if family(target.data_type) != "string" or (last and last[0] in NOT_LOOKED_UP):
        return None
    counts: dict[str, int] = {}
    for v in values:
        counts[v.strip()] = counts.get(v.strip(), 0) + 1
    found = [c for c in counts if c in ref.codes]
    if values:
        if len(found) < .5 * len(counts):
            return None
        note = f"{len(found)} of {len(counts)} distinct codes found in {ref.table}."
    else:
        table = ref.table.split(".")[-1].removeprefix("REF_")
        if max(name_score(src.name, table), name_score(target.name, ref.value_column)) < .7:
            return None
        note = f"{ref.table} looks like the lookup for this column; there are no sample rows to confirm it."
    missing = sorted(c for c in counts if c not in ref.codes)
    warnings = [] if values else [f"No sample rows: check the lookup codes against {ref.table}"]
    if missing:
        shown = ", ".join(missing[:5]) + (f" and {len(missing) - 5} more" if len(missing) > 5 else "")
        rows = pct(sum(counts[c] for c in missing), len(values))
        warnings.append(f"Codes {shown} are missing from {ref.table} ({rows} of rows): needs a business decision")
    col = f"{src.table or 'src'}.{quote(src.name)}"
    return Rule("lookup", f"COALESCE(ref.{quote(ref.value_column)}, 'UNKNOWN')",
                f"Look up {src.name} in {ref.table}; unmatched codes become UNKNOWN", warnings,
                [f"LEFT JOIN {ref.table} ref ON ref.{quote(ref.code_column)} = {col}"], note)
