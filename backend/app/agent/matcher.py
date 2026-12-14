"""Score source columns against a target column on four signals.

total = weighted(name, meaning, data_fit) over the signals that exist, plus a bonus for history.
"""
from dataclasses import dataclass, field

from app.agent.inputs import Column, PastMapping
from app.agent.types import data_fit
from app.agent.words import STOP, overlap, words
from app.models.spec import ColumnProfile

WEIGHTS = {"name": 0.45, "meaning": 0.15, "data_fit": 0.25, "history": 0.15}
Weights = dict[str, float]


@dataclass
class Match:
    source: str
    name: float
    meaning: float | None   # None when either column has no description
    data_fit: float
    history: float = 0.0
    evidence: list[str] = field(default_factory=list)

    @property
    def total(self) -> float:
        return total({k: v for k in WEIGHTS if (v := getattr(self, k)) is not None})

    @property
    def viable(self) -> bool:
        """Good enough to suggest. Fitting the type alone says nothing, so something must point here."""
        return self.data_fit > 0 and self.total >= .6 and (
            self.name >= .5 or self.history >= .6 or (self.meaning or 0) >= .6)

    def signals(self) -> dict[str, float | None]:
        return {**{k: getattr(self, k) for k in WEIGHTS}, "total": self.total}


def table_weights(*tables: list[str]) -> Weights:
    """Words that many columns share (CUSTOMER in a customer table) say little, so they count less."""
    weights: Weights = {}
    for names in tables:
        split = [set(words(n)) for n in names]
        for w in set().union(*split):
            share = sum(w in s for s in split) / max(len(split), 4)
            weights[w] = min(weights.get(w, 1.0), max(.25, 1 - 1.5 * max(0, share - .15)))
    return weights


def name_score(source: str, target: str, weights: Weights | None = None) -> float:
    return overlap(words(source), words(target), weights or {})


def meaning_score(source_desc: str, target_desc: str, weights: Weights | None = None) -> float:
    a, b = (tuple(w for w in words(d) if w not in STOP) for d in (source_desc, target_desc))
    return overlap(a, b, weights or {})


def total(signals: dict[str, float]) -> float:
    base = [k for k in signals if k != "history"]
    score = sum(WEIGHTS[k] * v for k, v in signals.items()) / (sum(WEIGHTS[k] for k in base) or 1)
    if signals.get("data_fit") == 0:
        score *= .3   # the values cannot be loaded, however alike the names are
    return round(min(1.0, score), 2)


def history_score(source: str, target: str, past: list[PastMapping]) -> tuple[float, list[str]]:
    """How alike the source is to one that was approved for this same target column."""
    best, evidence = 0.0, []
    for p in past:
        if words(p.target) != words(target):
            continue
        score = 1.0 if p.source.upper() == source.upper() else name_score(p.source, source)
        if score >= .6:
            best = max(best, score)
            evidence.append(f"{p.project}: {p.source} -> {p.target}" + (f" ({p.rule})" if p.rule else ""))
    return best, evidence[:3]


def _fit(source: Column, target: Column, profile: ColumnProfile) -> float:
    """Values of several patterns (10, 20.5, n/a) fit when at least half of them do."""
    fits = [(data_fit(source.data_type, target.data_type, p.pattern), p.pct) for p in profile.patterns]
    if not fits:
        return data_fit(source.data_type, target.data_type, None, profiled=False)
    return max(f for f, _ in fits) if sum(pct for f, pct in fits if f) >= 50 else 0.0


def rank(target: Column, sources: list[Column], profiles: dict[str, ColumnProfile],
         past: list[PastMapping], weights: Weights) -> list[Match]:
    """Every source column scored against one target column, best first."""
    out = []
    for s in sources:
        p = profiles[s.key]
        meaning = (meaning_score(s.description, target.description, weights)
                   if s.description and target.description else None)
        history, evidence = history_score(s.name, target.name, past)
        out.append(Match(s.key, _name(s, target, weights), meaning,
                         _fit(s, target, p), history, evidence))
    return sorted(out, key=lambda m: (-m.total, -m.name))


def _name(source: Column, target: Column, weights: Weights) -> float:
    """With several tables, the table helps: CUSTOMERS.CITY can be CUSTOMER_CITY."""
    plain = name_score(source.name, target.name, weights)
    if not source.near or plain < .3:
        return plain
    return max(plain, name_score(f"{source.near}_{source.name}", target.name, weights))


def assign(ranked: dict[str, list[Match]], same: dict[str, str] | None = None) -> dict[str, Match | None]:
    """Give each target its best source. A source already taken by a better match needs a strong
    score to be used twice, so one column does not fill every loosely similar target.
    `same` names the columns that are equal because the tables are joined on them."""
    same = same or {}
    pairs = sorted(((m.total, m.name, t, m) for t, ms in ranked.items() for m in ms if m.viable),
                   key=lambda x: (-x[0], -x[1]))
    chosen: dict[str, Match | None] = dict.fromkeys(ranked)
    taken: dict[str, float] = {}
    for score, _, target, match in pairs:
        column = same.get(match.source, match.source)
        if chosen[target] is None and (column not in taken or score >= .85):
            chosen[target] = match
            taken.setdefault(column, score)
    for target, match in chosen.items():
        # Read a join key before the join, so it is kept when the other table has no match.
        first = next((m for m in ranked[target] if match and m.source == same.get(match.source)), None)
        if first and first.viable and first.total >= match.total - .15:
            chosen[target] = first
    return chosen
