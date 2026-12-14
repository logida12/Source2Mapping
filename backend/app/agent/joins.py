"""Work out how several source tables fit together, and write the joins as SQL.

One table is the main one: each of its rows becomes one target row. The others are joined to it, directly or
through another table. Keys come from declared foreign keys, names and, when there are sample rows, values.

A column of the main table is known by its name (CUST_ID) and has the SQL alias src. A column of a joined
table is known by alias and name (customers.CITY), which is also how it is written in SQL.
"""
import re
from collections import Counter
from dataclasses import dataclass, field

import sqlglot
from sqlglot import exp
from sqlglot.errors import SqlglotError

from app.agent.inputs import Column, InputError, Table
from app.agent.matcher import name_score
from app.agent.rules import quote, translate
from app.agent.types import family
from app.agent.words import overlap, words
from app.config import settings
from app.models.spec import JoinKey, JoinOption, Mapping, SourceTable, Spec, TableJoin

MAIN = "src"
KEYISH = {"ID", "NUMBER", "CODE", "KEY"}
KEY_TYPES = {"string", "integer", "decimal"}
# Words in a table name that say nothing about what the rows are.
TABLE_NOISE = {"DIM", "FACT", "FCT", "STG", "STAGING", "TBL", "TABLE", "RAW", "DW", "MASTER", "MST", "HEADER", "T", "VW"}
SQL_WORDS = """ALL AND ANY AS ASC BY CASE COLUMN CROSS CURRENT DATE DEFAULT DESC DISTINCT ELSE END
    EXISTS FILTER FROM FULL GROUP HAVING IN INDEX INNER INTERVAL INTO IS JOIN KEY LEFT LIKE LIMIT NATURAL NOT NULL ON OR
    ORDER OUTER OVER PARTITION PRIMARY QUALIFY REFERENCES RIGHT ROW ROWS SAMPLE SELECT SEMI SESSION SET SYSTEM TABLE
    THEN TIME TIMESTAMP TO TRANSACTION UNION UNIQUE USER USING VALUES VIEW WHEN WHERE WINDOW WITH"""
RESERVED = {MAIN.upper(), "REF", *SQL_WORDS.split()}
SORTABLE = {"yyyyMMdd", "yyyy-MM-dd", "timestamp", "placeholder 00000000"}   # text that sorts by time


# ----- Names -----
def short(table: str) -> str:
    """CRM.STG_CUSTOMERS -> CUSTOMER: what one row of the table is."""
    parts = [p for p in re.split(r"[\W_]+", re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", table.split(".")[-1]).upper()) if p]
    kept = [p for p in parts if p not in TABLE_NOISE] or parts
    last = kept[-1]
    if len(last) > 3:
        last = re.sub(r"IES$", "Y", last) if last.endswith("IES") else re.sub(r"(SS|X|CH|SH)ES$", r"\1", last) \
            if re.search(r"(SS|X|CH|SH)ES$", last) else re.sub(r"(?<!S)S$", "", last)
    return "_".join([*kept[:-1], last])


def aliases(tables: list[Table]) -> list[str]:
    """src for the first table, and a readable name for each of the others."""
    out = [MAIN]
    for t in tables[1:]:
        base = re.sub(r"\W+", "_", t.name.split(".")[-1]).lower()[:30].strip("_") or "t"
        base = f"t_{base}" if base[0].isdigit() else f"{base}_t" if base.upper() in RESERVED else base
        name, n = base, 2
        while name in out:
            name, n = f"{base}_{n}", n + 1
        out.append(name)
    return out


def split(key: str, known: set[str]) -> tuple[str, str]:
    """customers.CITY -> (customers, CITY), and CUST_ID -> (src, CUST_ID)."""
    alias, dot, column = key.partition(".")
    return (alias, column) if dot and alias in known else (MAIN, key)


def column_sql(key: str, known: set[str]) -> str:
    alias, column = split(key, known)
    return f"{alias}.{quote(column)}"


# ----- How well two sets of columns match -----
@dataclass
class Measured:
    match_pct: float   # rows on the left that find a row on the right
    share: float       # the same, leaving out rows with an empty key
    max_rows: int      # most rows on the right with one key
    trim: bool         # spaces must be trimmed for the values to match


def measure(left: list[list[str]], right: list[list[str]], numeric: bool = False) -> Measured | None:
    """Values by key column. None when either side has no rows."""
    if not left or not right or not left[0] or not right[0]:
        return None

    def keys(columns: list[list[str]], trim: bool) -> list[tuple | None]:
        def clean(v: str) -> str:
            v = v.strip() if trim or numeric else v
            return v.lstrip("0") or "0" if numeric and v else v
        return [tuple(map(clean, row)) if all(v.strip() for v in row) else None for row in zip(*columns, strict=False)]

    best = None
    for trim in (False, True):
        a, b = keys(left, trim), Counter(k for k in keys(right, trim) if k)
        filled = [k for k in a if k]
        hits = sum(k in b for k in filled)
        found = Measured(round(100 * hits / len(a), 1), hits / max(len(filled), 1), max(b.values(), default=0), trim)
        if best is None or found.match_pct > best.match_pct:
            best = found
    return best


# ----- Find the joins -----
@dataclass
class Edge:
    left: int
    right: int
    keys: list[tuple[Column, Column]]
    name: float
    declared: bool
    found: Measured | None
    unique: bool | None   # one row per key on the right; None when nothing says so

    @property
    def score(self) -> float:
        name = 1.0 if self.declared else self.name
        if self.found:
            value = .5 * name + .35 * self.found.share + .15 * bool(self.unique)
            return max(value, .7) if self.declared else value
        return .97 if self.declared else .55 * name + (.3 if self.unique else .1)


Rows = dict[str, dict[str, list[str]]]   # values by table and column name


def _generic(c: Column) -> bool:
    """ID, CODE or NAME alone: it only means something together with its table."""
    return set(words(c.name)) <= KEYISH | {"NAME"}


def _alike(x: Column, a: Table, y: Column, b: Table) -> float:
    own = f"{short(a.name)}_{x.name}" if _generic(x) else x.name
    other = f"{short(b.name)}_{y.name}" if _generic(y) else y.name
    return name_score(own, other)


def _edge(i: int, k: int, tables: list[Table], rows: Rows, keys: list[tuple[Column, Column]], name: float,
          declared: bool = False) -> Edge:
    a, b = tables[i], tables[k]
    left, right = ([rows.get(t.name, {}).get(c.name, []) for c in side]
                   for t, side in ((a, [x for x, _ in keys]), (b, [y for _, y in keys])))
    numeric = all(family(c.data_type) in {"integer", "decimal"} for pair in keys for c in pair)
    found = measure(left, right, numeric) if all(left) and all(right) else None
    by_key = bool(b.primary) and {c.upper() for c in b.primary} <= {y.name.upper() for _, y in keys}
    unique = found.max_rows <= 1 and (by_key or len(right[0]) > 1) if found else True if by_key else None
    return Edge(i, k, keys, name, declared, found, unique)


def _edges(tables: list[Table], rows: Rows) -> list[Edge]:
    out: list[Edge] = []
    for i, a in enumerate(tables):
        for k, b in enumerate(tables):
            if i == k:
                continue
            out += _declared(i, k, tables, rows)
            pairs = sorted(((n, x, y) for y in b.columns for x in a.columns
                            if family(x.data_type) in KEY_TYPES and family(y.data_type) in KEY_TYPES
                            and (n := _alike(x, a, y, b)) >= .6), key=lambda p: -p[0])
            composite = _composite(a, b, pairs)
            if composite:
                out.append(_edge(i, k, tables, rows, composite, min(n for n, *_ in pairs)))
            for n, x, y in pairs:
                e = _edge(i, k, tables, rows, [(x, y)], n)
                if not (set(words(y.name)) & KEYISH or e.unique):
                    continue
                if e.found and not e.found.share and n < .9:
                    continue
                out.append(_widen(e, tables, rows, pairs) if e.unique is False else e)
    return out


def _declared(i: int, k: int, tables: list[Table], rows: Rows) -> list[Edge]:
    """Foreign keys in the DDL, read in both directions."""
    out = []
    for left, right, flip in ((i, k, False), (k, i, True)):
        child, parent = tables[left], tables[right]
        for columns, name, refs in child.foreign:
            if parent.name.split(".")[-1].upper() != name.split(".")[-1].upper():
                continue
            pairs = [(child.find(x), parent.find(y)) for x, y in zip(columns, refs or parent.primary, strict=False)]
            if pairs and all(x and y for x, y in pairs):
                keys = [(y, x) for x, y in pairs] if flip else pairs
                out.append(_edge(i, k, tables, rows, keys, 1.0, declared=True))
    return out


def _composite(a: Table, b: Table, pairs: list[tuple[float, Column, Column]]) -> list[tuple[Column, Column]]:
    """A key of several columns, when the left table has every one of them."""
    if len(b.primary) < 2:
        return []
    found = [next(((x, y) for n, x, y in pairs if n >= .8 and y.name.upper() == p.upper()), None) for p in b.primary]
    return found if all(found) else []


def _widen(e: Edge, tables: list[Table], rows: Rows, pairs: list[tuple[float, Column, Column]]) -> Edge:
    """The key repeats on the right. Add another column with the same name in both, if that makes it unique."""
    x0, y0 = e.keys[0]
    for n, x, y in pairs:
        if n >= .9 and x is not x0 and y is not y0:
            wider = _edge(e.left, e.right, tables, rows, [(x0, y0), (x, y)], min(e.name, n))
            if wider.unique and wider.found and wider.found.share >= .5:
                return wider
    return e


@dataclass
class Plan:
    tables: list[Table]              # the main table first, then in the order they are joined
    aliases: list[str]
    joins: list[TableJoin] = field(default_factory=list)
    why: str = ""
    same: dict[str, str] = field(default_factory=dict)   # a joined key column and the one it equals


def plan(tables: list[Table], rows: Rows, target: Table, main: str | None = None) -> Plan:
    if len(tables) == 1:
        return Plan(tables, [MAIN])
    edges = _edges(tables, rows)
    roots = range(len(tables))
    if main:
        wanted = main.strip().split(".")[-1].upper()
        roots = [i for i, t in enumerate(tables) if t.name.split(".")[-1].upper() == wanted]
        if not roots:
            raise InputError(f"There is no source table called {main}. Tables: {', '.join(t.name for t in tables)}.")
    best = {t.name: [max((name_score(c.name, t2.name) for c in t.columns), default=0) for t2 in target.columns]
            for t in tables}
    top = [max(v[n] for v in best.values()) for n in range(len(target.columns))]

    def fit(root: int) -> tuple[float, float, float]:
        tree = _tree(root, len(tables), edges)
        rows_kept = sum(e.score - .5 * (e.unique is not True) for e in tree) / (len(tables) - 1)
        alike = overlap(words(short(tables[root].name)), words(short(target.name)), {})
        covers = sum(v == t and t >= .6 for v, t in zip(best[tables[root].name], top, strict=True)) / len(top)
        return rows_kept + alike + .5 * covers, alike, rows_kept

    scored = {r: fit(r) for r in roots}
    root = max(scored, key=lambda r: scored[r][0])
    tree = _tree(root, len(tables), edges)
    joined = [e.right for e in tree]
    order = [root, *joined, *(i for i in range(len(tables)) if i != root and i not in joined)]
    ordered = [tables[i] for i in order]
    names = dict(zip(order, aliases(ordered), strict=True))
    why = ("Chosen when the job was started." if main else
           f"Its name matches {target.name}." if scored[root][1] >= .6 else
           "The other tables have at most one row for each of its rows." if scored[root][2] >= .8 else
           "Its columns match the target best.")
    same: dict[str, str] = {}
    for e in tree:
        for x, y in e.keys:
            left = _key(names[e.left], x)
            same[_key(names[e.right], y)] = same.get(left, left)
    by_right = {e.right: e for e in tree}
    joins = [_join(tables[i], names[i], names, by_right.get(i), edges, same) for i in order[1:]]
    return Plan(ordered, [names[i] for i in order], joins, why, same)


def _tree(root: int, size: int, edges: list[Edge]) -> list[Edge]:
    """Join the table with the best key next, until no table can be reached."""
    inside, out = [root], []
    while len(inside) < size:
        reach = [e for e in edges if e.left in inside and e.right not in inside]
        if not reach:
            break
        best = max(reach, key=lambda e: (round(e.score, 3), -inside.index(e.left)))
        out.append(best)
        inside.append(best.right)
    return out


def _key(alias: str, c: Column) -> str:
    return c.name if alias == MAIN else f"{alias}.{c.name}"


def _join(table: Table, alias: str, names: dict[int, str], edge: Edge | None, edges: list[Edge],
          same: dict[str, str]) -> TableJoin:
    if edge is None:
        return TableJoin(table=table.name, alias=alias, status="gap", rationale="No matching key columns were found.")

    def keys(e: Edge) -> list[JoinKey]:
        return [JoinKey(left=_key(names[e.left], x), right=_key(names[e.right], y), trim=bool(e.found and e.found.trim))
                for x, y in e.keys]

    chosen = keys(edge)

    def root(k: JoinKey) -> str:
        return same.get(k.left, k.left)

    others, seen = [], {tuple((root(k), k.right) for k in chosen)}
    for e in sorted((e for e in edges if e.right == edge.right and e is not edge and e.score >= .6), key=lambda e: -e.score):
        ks = keys(e)
        mark = tuple((root(k), k.right) for k in ks)
        # Skip a path through a table that is itself joined after this one.
        if mark in seen or any(split(k.left, set(names.values()))[0] == alias for k in ks):
            continue
        seen.add(mark)
        others.append((e, ks))
    j = TableJoin(
        table=table.name, alias=alias, status="review", keys=chosen, confidence=min(99, round(100 * edge.score)),
        declared=edge.declared, match_pct=edge.found.match_pct if edge.found else None,
        max_rows=edge.found.max_rows if edge.found else None, rationale=_why(edge, table),
        alternatives=[JoinOption(keys=ks, score=min(99, round(100 * e.score))) for e, ks in others[:3]])
    j.warnings = warnings(j)
    close = next((ks for e, ks in others if e.score >= edge.score - .1 and len(ks) == 1 and len(chosen) == 1
                  and ks[0].right == chosen[0].right), None)
    if close:
        j.warnings.append(f"{close[0].left} also fits: check which one is meant")
    j.status = "recommended" if j.confidence >= settings.confidence_threshold and not j.warnings else "review"
    return j


def _why(e: Edge, table: Table) -> str:
    out = ["The foreign key is declared in the schema." if e.declared else
           "The key columns have the same name." if e.name >= .95 else "The key columns have similar names."]
    if e.found:
        out.append(f"{e.found.match_pct:g}% of sample rows find a match.")
    if e.unique:
        out.append(f"{table.name} has one row per key.")
    return " ".join(out)


def warnings(j: TableJoin) -> list[str]:
    out = []
    if j.match_pct is None and not j.declared:
        out.append("No sample rows: check the join keys")
    elif j.match_pct is not None and j.match_pct < 95:
        rest = round(100 - j.match_pct, 1)
        out.append(f"{rest:g}% of rows have no match in {j.table}"
                   + (". The sample files may hold different records" if j.match_pct < 50 else ""))
    if (j.max_rows or 0) > 1 and not j.latest_by:
        out.append(f"{j.table} has up to {j.max_rows} rows per key, so target rows would repeat")
    return out


# ----- Which joins a load needs -----
def mentions(sql: str, alias: str) -> bool:
    return bool(re.search(rf"(?<![\w.])[`\"]?{re.escape(alias)}[`\"]?\s*\.", sql, re.IGNORECASE))


def needed(joins: list[TableJoin], mappings: list[Mapping]) -> list[TableJoin]:
    """Joins the mappings read from, and those on the way to them, each after the ones it depends on.

    A join that keeps only matching rows always counts, as it decides which rows are loaded.
    """
    if not joins:
        return []
    sql = " ".join(s for m in mappings if m.status != "rejected" for s in (m.expression, *m.joins) if s)
    known = {j.alias for j in joins}
    by_alias = {j.alias: j for j in joins}
    todo = [j.alias for j in joins if mentions(sql, j.alias) or (j.kind == "inner" and j.status != "rejected")]
    want: set[str] = set()
    while todo:
        alias = todo.pop()
        if alias not in want:
            want.add(alias)
            todo += [a for k in by_alias[alias].keys if (a := split(k.left, known)[0]) != MAIN]
    out: list[TableJoin] = []
    placed = {MAIN}
    while len(out) < len(want):
        ready = [j for j in joins if j.alias in want - placed
                 and all(split(k.left, known)[0] in placed for k in j.keys)]
        if not ready:   # only possible when joins depend on each other
            return out + [j for j in joins if j.alias in want - placed]
        out += ready
        placed |= {j.alias for j in ready}
    return out


def undecided(joins: list[TableJoin], mappings: list[Mapping]) -> list[TableJoin]:
    return [j for j in needed(joins, mappings) if j.status in {"review", "gap"}]


# ----- SQL -----
def condition(j: TableJoin, spec: Spec) -> str:
    """The key comparison in Databricks SQL."""
    return " AND ".join(f"{right} = {left}" for left, right in (_sides(k, j, spec) for k in j.keys))


def _sides(k: JoinKey, j: TableJoin, spec: Spec) -> tuple[str, str]:
    known = spec.aliases()
    kinds = [family(spec.source_profile[key].data_type) for key in (k.left, k.right)]
    mixed = "string" in kinds and kinds[0] != kinds[1]
    out = []
    for key, kind in zip((k.left, k.right), kinds, strict=True):
        sql = column_sql(key, known)
        sql = f"CAST({sql} AS STRING)" if mixed and kind != "string" else sql
        out.append(f"TRIM({sql})" if k.trim and kind == "string" else sql)
    return out[0], out[1]


def join_sql(j: TableJoin, spec: Spec) -> str:
    """LEFT JOIN … ON …, in the spec's dialect."""
    where = sqlglot.transpile(j.where, read=spec.dialect, write="databricks")[0] if j.where else ""
    on, table = condition(j, spec), f"{j.table} {j.alias}"
    if j.latest_by:
        part = ", ".join(_sides(k, j, spec)[1] for k in j.keys)
        table = (f"(\n  SELECT * FROM {table}" + (f"\n  WHERE {where}" if where else "")
                 + f"\n  QUALIFY ROW_NUMBER() OVER (PARTITION BY {part}"
                   f" ORDER BY {column_sql(j.latest_by, spec.aliases())} DESC NULLS LAST) = 1\n) {j.alias}")
    elif where:
        on += f" AND ({where})"
    sql = f"{'INNER' if j.kind == 'inner' else 'LEFT'} JOIN {table} ON {on}"
    if spec.dialect == "databricks":
        return sql
    start = "SELECT 1 FROM t AS src "
    return translate(start + sql, spec.dialect).removeprefix(start)


# ----- A reviewer's changes -----
def sortable(key: str, spec: Spec) -> bool:
    """Whether the newest row can be found with this column. Dates such as 03/04/2025 do not sort as text."""
    p = spec.source_profile[key]
    if family(p.data_type) in {"date", "timestamp", "integer", "decimal"}:
        return True
    return bool(p.patterns) and all(x.pattern in SORTABLE for x in p.patterns)


def check_filter(where: str, j: TableJoin, spec: Spec) -> str:
    """Parse the filter and write it again, so only a condition on this one table can get through."""
    try:
        trees = sqlglot.parse(where, read=spec.dialect)
    except SqlglotError as e:
        raise ValueError(f"The filter for {j.table} cannot be read.") from e
    if len(trees) != 1 or not isinstance(trees[0], exp.Condition) or trees[0].find(exp.Query):
        raise ValueError(f"The filter for {j.table} must be one condition, such as {j.alias}.STATUS = 'A'.")
    names = {split(k, spec.aliases())[1].upper(): split(k, spec.aliases())[1]
             for k in spec.source_profile if split(k, spec.aliases())[0] == j.alias}
    for c in trees[0].find_all(exp.Column):
        if c.table.lower() not in {"", j.alias} or c.name.upper() not in names:
            raise ValueError(f"The filter for {j.table} uses {c.sql()}, which is not one of its columns.")
        c.set("table", exp.to_identifier(j.alias))
    return trees[0].sql(spec.dialect, comments=False)


def revise(draft: TableJoin, sent: TableJoin, spec: Spec, values: dict[str, list[str]]) -> TableJoin:
    """The agent's join with the reviewer's choices. Everything else the browser sends is ignored."""
    if sent.status not in {"approved", "rejected"}:
        return draft.model_copy(deep=True)
    j = draft.model_copy(deep=True, update={
        "status": sent.status, "kind": sent.kind, "latest_by": sent.latest_by or None,
        "where": (sent.where or "").strip() or None})
    known = spec.aliases()
    if sent.status == "rejected":
        return j
    if not sent.keys:
        raise ValueError(f"Choose the key columns that join {j.table}.")
    for k in sent.keys:
        if k.left not in spec.source_profile or k.right not in spec.source_profile:
            raise ValueError(f"{k.left} or {k.right} is not a source column.")
        if split(k.right, known)[0] != j.alias or split(k.left, known)[0] == j.alias:
            raise ValueError(f"Join {j.table} to another table with one of its own columns.")
    if j.where:
        j.where = check_filter(j.where, j, spec)
    if j.latest_by and (split(j.latest_by, known)[0] != j.alias or j.latest_by not in spec.source_profile
                        or not sortable(j.latest_by, spec)):
        raise ValueError(f"{j.latest_by} cannot be used to find the latest row.")
    changed = [(k.left, k.right) for k in sent.keys] != [(k.left, k.right) for k in draft.keys]
    if changed or j.where or j.latest_by != draft.latest_by:
        left, right = ([values.get(getattr(k, side), []) for k in sent.keys] for side in ("left", "right"))
        kinds = {family(spec.source_profile[key].data_type) for k in sent.keys for key in (k.left, k.right)}
        # A filter changes which rows match, so only the test load can measure it.
        found = None if j.where or not all(left) or not all(right) else measure(left, right, kinds <= {"integer", "decimal"})
        j.match_pct, j.max_rows = (found.match_pct, found.max_rows) if found else (None, None)
        trim = found.trim if found else any(k.trim for k in draft.keys) and not changed
        j.keys = [JoinKey(left=k.left, right=k.right, trim=trim) for k in sent.keys]
        if changed:
            j.declared, j.confidence, j.rationale = False, 0, "A reviewer chose these keys."
        j.warnings = [w for w in warnings(j) if found or not w.startswith("No sample rows")]
    j.reviewer_decision = "edit" if j.choices() != draft.choices() else "approve"
    return j


def check_order(joins: list[TableJoin]) -> None:
    """Every join must lead back to the main table."""
    known, placed = {j.alias for j in joins}, {MAIN}
    left = [j for j in joins if j.status != "rejected" and j.keys]
    while left:
        ready = [j for j in left if all(split(k.left, known)[0] in placed for k in j.keys)]
        if not ready:
            off = {j.alias for j in joins if j.status == "rejected" or not j.keys}
            loop = [j for j in left if not any(split(k.left, known)[0] in off for k in j.keys)]
            if len(loop) == len(left):
                raise ValueError(f"{' and '.join(j.table for j in loop)} are joined to each other, "
                                 "but not to the main table.")
            return   # joined through a table that still needs a decision
        placed |= {j.alias for j in ready}
        left = [j for j in left if j not in ready]


def source_tables(p: Plan, rows: Rows) -> list[SourceTable]:
    return [SourceTable(name=t.name, alias=a, why=p.why if a == MAIN else "",
                        rows=max((len(v) for v in rows.get(t.name, {}).values()), default=0))
            for t, a in zip(p.tables, p.aliases, strict=True)]

