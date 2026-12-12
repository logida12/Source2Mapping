"""Score source columns against a target column on four signals.

total = weighted(name, meaning, data_fit, history); weights are tunable.
"""
from difflib import SequenceMatcher

ABBREVIATIONS = {
    "CUST": "CUSTOMER", "ID": "ID", "FNAME": "FIRST NAME", "LNAME": "LAST NAME",
    "DOB": "DATE OF BIRTH", "SSN": "SSN", "NO": "NUMBER", "ACCT": "ACCOUNT",
    "BAL": "BALANCE", "TYP": "TYPE", "CD": "CODE", "TS": "TIMESTAMP", "ADDR": "ADDRESS",
    "NM": "NAME", "DT": "DATE",
}
WEIGHTS = {"name": 0.45, "meaning": 0.15, "data_fit": 0.25, "history": 0.15}


def expand(column: str) -> str:
    if column.upper() in ABBREVIATIONS:
        return ABBREVIATIONS[column.upper()]
    return " ".join(ABBREVIATIONS.get(p, p) for p in column.upper().split("_"))


def name_score(source: str, target: str) -> float:
    return round(SequenceMatcher(None, expand(source), expand(target).replace("_", " ")).ratio(), 2)


def meaning_score(source_desc: str, target_desc: str) -> float:
    """Word overlap; swap in an LLM/embedding call when settings.llm_model is set."""
    a, b = set(source_desc.lower().split()), set(target_desc.lower().split())
    return round(len(a & b) / len(b), 2) if b else 0.0


def total(signals: dict[str, float]) -> float:
    return round(min(1.0, sum(WEIGHTS[k] * signals.get(k, 0.0) for k in WEIGHTS) / 0.85), 2)
