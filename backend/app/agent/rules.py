"""Choose a rule_type and expression for a matched column."""
from app.agent.types import family
from app.models.spec import ColumnProfile

AUDIT_COLUMNS = {"LOAD_TS": ("audit", "current_timestamp()", "Load timestamp set by the pipeline")}


def choose_rule(src: str, profile: ColumnProfile, target_type: str) -> tuple[str, str, str]:
    """Return (rule_type, expression, business_rule)."""
    pats = {p.pattern: p.pct for p in profile.patterns}
    if profile.pii_class == "PII":
        expr = (f"CASE WHEN src.{src} IS NULL OR TRIM(src.{src}) = '' THEN NULL "
                f"ELSE CONCAT('***-**-', RIGHT(src.{src}, 4)) END")
        return "masking", expr, "Mask to last 4 digits: ***-**-NNNN; empty values stay empty"
    if family(target_type) == "date" and "yyyyMMdd" in pats:
        ph = pats.get("placeholder 00000000")
        expr = f"TO_DATE(src.{src}, 'yyyyMMdd')"
        if ph:
            expr = f"CASE WHEN src.{src} = '00000000' THEN NULL ELSE {expr} END"
        return "type_conversion", expr, "Convert yyyyMMdd text to a date"
    if family(profile.data_type) != family(target_type):
        return "type_conversion", f"CAST(src.{src} AS {target_type})", f"Convert to {target_type}"
    if family(target_type) == "string":
        return "trim", f"TRIM(src.{src})", "Trim spaces"
    return "direct", f"src.{src}", f"Copy {src} as is"
