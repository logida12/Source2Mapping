"""Read source and target tables from Databricks: their columns, keys and sample rows."""
import json
import re
from dataclasses import dataclass

import sqlglot
from sqlglot import exp
from sqlglot.tokens import TokenType

from app.agent import pipeline
from app.agent.inputs import MAX_TABLES, Column, File, InputError, Table, data_type, read_tables
from app.agent.joins import MAIN, split
from app.config import settings
from app.models.spec import Spec, TableJoin
from app.services.databricks import DatabaseError, Databricks, Unknown, quote

LISTED = 5000
PLAIN = re.compile(r"\w+(\.\w+)*")   # names that need no quotes, as they go into the SQL as they are


@dataclass
class Described:
    table: Table
    defaults: set[str]   # columns the database fills in when a load leaves them out
    exact: bool          # read from the definition, so identity and default columns are known


def catalogs(side: str = "source") -> list[str]:
    """Catalogs the app may read from. The token may allow more; this keeps people to the agreed ones."""
    dev = [settings.databricks_dev_catalog] if settings.databricks_dev_catalog else []
    if side == "target":
        return dev
    return list(dict.fromkeys([*(c.strip() for c in settings.databricks_source_catalogs.split(",") if c.strip()), *dev]))


def list_tables(db: Databricks, side: str) -> list[dict]:
    """Tables to choose from: catalog.schema.table for sources, schema.table for targets."""
    if not catalogs(side):
        raise InputError("Set RAINAI_DATABRICKS_DEV_CATALOG to choose a target table." if side == "target"
                         else "Set RAINAI_DATABRICKS_SOURCE_CATALOGS to choose source tables.")
    out = []
    for c in catalogs(side):
        found = db.run(f"SELECT table_schema, table_name, comment FROM {quote(c)}.information_schema.tables "
                       "WHERE table_schema <> 'information_schema' ORDER BY table_schema, table_name", row_limit=LISTED)
        for schema, name, comment in found.rows:
            full = f"{schema}.{name}" if side == "target" else f"{c}.{schema}.{name}"
            if PLAIN.fullmatch(full) and not name.startswith("_rainai_"):
                out.append({"name": full, "comment": comment or ""})
    return out


def describe(db: Databricks, full: str) -> Described:
    """A table's columns and keys. `full` is catalog.schema.table."""
    catalog, schema, name = full.split(".")
    columns = db.run(
        f"SELECT column_name, full_data_type, is_nullable, comment FROM {quote(catalog)}.information_schema.columns "
        "WHERE table_schema = lower(:schema) AND table_name = lower(:name) ORDER BY ordinal_position",
        {"schema": schema, "name": name}).rows
    if not columns:
        raise InputError(f"{full} does not exist in Databricks, or this connection may not read it.")
    table = Table(full, [Column(c, data_type(t), null != "NO", note or "") for c, t, null, note in columns])
    # information_schema always says that no column is an identity or has a default, so read the definition too.
    ddl = _definition(db, full)
    if not ddl:
        return Described(table, set(), False)
    defined, node = ddl
    table.primary, table.foreign = defined.primary, defined.foreign
    for c in table.columns:
        c.identity = bool((d := defined.find(c.name)) and d.identity)
    filled = {c.name.upper() for c in node.find_all(exp.ColumnDef) if any(
        isinstance(k.kind, exp.DefaultColumnConstraint | exp.ComputedColumnConstraint
                   | exp.GeneratedAsIdentityColumnConstraint | exp.GeneratedAsRowColumnConstraint) for k in c.constraints)}
    return Described(table, filled, True)


def _definition(db: Databricks, full: str) -> tuple[Table, exp.Expression] | None:
    """The CREATE TABLE statement. None for views, and for definitions that cannot be read."""
    try:
        text = _column_list(db.run(f"SHOW CREATE TABLE {quote(full)}").one() or "")
        return read_tables([File("definition.sql", text.encode())], "Table")[0], sqlglot.parse_one(text, read="databricks")
    except Unknown:
        raise
    except (DatabaseError, InputError, sqlglot.errors.SqlglotError):
        return None


def _column_list(ddl: str) -> str:
    """CREATE TABLE t (...) without what follows or masks columns, which the parser does not know."""
    ddl = re.sub(r"\bMASK\s+[\w`.]+(\s+USING\s+COLUMNS\s*\([^)]*\))?", "", ddl)
    depth = 0
    for t in sqlglot.tokenize(ddl, read="databricks"):
        depth += (t.token_type == TokenType.L_PAREN) - (t.token_type == TokenType.R_PAREN)
        if t.token_type == TokenType.R_PAREN and not depth:
            return ddl[:t.end + 1]
    return ddl


def _source_name(name: str) -> str:
    name = name.strip().replace("`", "")
    if name.count(".") != 2 or not PLAIN.fullmatch(name):
        raise InputError(f"Write {name[:120]} as catalog.schema.table, with letters, digits and underscores only.")
    if name.split(".")[0].lower() not in {c.lower() for c in catalogs()}:
        raise InputError(f"This app may not read the catalog {name.split('.')[0]}. "
                         f"Allowed: {', '.join(catalogs()) or 'none'}.")
    return name


def target_table(db: Databricks, name: str) -> Table:
    """A target table, from the DEV catalog. Its catalog is left out, as it differs for each environment."""
    name = name.strip().replace("`", "")
    if name.count(".") != 1 or not PLAIN.fullmatch(name):
        raise InputError("Write the target table as schema.table.")
    if not settings.databricks_dev_catalog:
        raise InputError("Set RAINAI_DATABRICKS_DEV_CATALOG to choose a target table.")
    table = describe(db, f"{settings.databricks_dev_catalog}.{name}").table
    table.name = name
    return table


def add_sources(db: Databricks, files: pipeline.JobFiles, names: list[str]) -> None:
    """Put the tables and their sample rows in `files`, ready for the agent."""
    names = list(dict.fromkeys(_source_name(n) for n in names if n.strip()))
    if not names:
        raise InputError("Choose a source table.")
    if len(names) > MAX_TABLES:
        raise InputError(f"Choose up to {MAX_TABLES} source tables.")
    files.tables = [describe(db, n).table for n in names]
    main = (files.source_table or "").strip().replace("`", "").lower() or None
    files.rows, cut = {}, set()
    for t in files.tables:
        small = len(names) == 1 or t.name.lower() == main
        files.rows[t.name], more = _rows(db, t, settings.profile_rows if small else pipeline.JOINED_ROWS)
        if more:
            cut.add(t.name)
    if len(names) > 1:
        plan = pipeline.read_source(files, files.target_schema if isinstance(files.target_schema, Table)
                                    else pipeline.read.read_table(files.target_schema, "Target schema"))[0]
        files.source_table = plan.tables[0].name
        _match(db, files.tables, plan.joins, plan.aliases, plan.tables[0].name, files.rows, cut)


def read_again(db: Databricks, spec: Spec) -> dict[str, dict[str, list[str]]]:
    """Sample rows for a job whose rows are no longer in memory."""
    known = spec.aliases()
    tables = [Table(t.name, [Column(split(c, known)[1], p.data_type) for c, p in spec.source_profile.items()
                             if split(c, known)[0] == t.alias]) for t in spec.tables()]
    rows, cut = {}, set()
    for n, t in enumerate(tables):
        _source_name(t.name)   # the allowed catalogs may have changed since
        rows[t.name], more = _rows(db, t, pipeline.JOINED_ROWS if n else settings.profile_rows)
        if more:
            cut.add(t.name)
    _match(db, tables, spec.joins, list(known), tables[0].name, rows, cut)
    return rows


def _text(c: Column, alias: str = "t") -> str:
    """A column as text. Binary values cannot be read as text."""
    sql = f"{alias}.{quote(c.name)}"
    if "BINARY" in c.data_type.upper():
        return "CAST(NULL AS STRING)"
    nested = re.match(r"(ARRAY|MAP|STRUCT|VARIANT)", c.data_type.upper())
    return f"to_json({sql})" if nested else f"CAST({sql} AS STRING)"


def _rows(db: Databricks, t: Table, limit: int, where: str = "", params: dict[str, str] | None = None,
          ) -> tuple[dict[str, list[str]], bool]:
    """Values by column, and whether the table has more rows than were read."""
    columns = ", ".join(f"{_text(c)} AS {quote(c.name)}" for c in t.columns)
    got = db.run(f"SELECT {columns} FROM {quote(t.name)} t{where} LIMIT {limit}", params, row_limit=limit)
    values = {c.name: [r[n] or "" for r in got.rows] for n, c in enumerate(t.columns)}
    return values, got.truncated or len(got.rows) >= limit


def _match(db: Databricks, tables: list[Table], joins: list[TableJoin], known: list[str], main: str,
           rows: dict[str, dict[str, list[str]]], cut: set[str]) -> None:
    """Large joined tables: read the rows that belong to the main rows, instead of any rows.

    Otherwise a good key seems to have no match, and repeated keys stay hidden.
    """
    by_name, names = {t.name: t for t in tables}, {MAIN: main, **{j.alias: j.table for j in joins}}
    for j in joins:
        if j.table not in cut or not j.keys:
            continue
        left = []
        for k in j.keys:
            alias, column = split(k.left, set(known))
            values = rows[names[alias]].get(column, [])
            left.append([v.strip() for v in (values[:settings.profile_rows] if alias == MAIN else values)])
        wanted = sorted({"\x01".join(v) for v in zip(*left, strict=True) if all(v)})
        t = by_name[j.table]
        right = [t.find(split(k.right, set(known))[1]) for k in j.keys]
        key = f"concat_ws(char(1), {', '.join(f'trim({_text(c)})' for c in right)})"
        found, _ = _rows(db, t, pipeline.JOINED_ROWS,
                         f" WHERE {key} IN (SELECT explode(from_json(:keys, 'array<string>')))", {"keys": json.dumps(wanted)})
        if any(found.values()):
            rows[j.table] = found

