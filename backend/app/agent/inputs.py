"""Read the uploaded files: table schemas (DDL or CSV), sample rows, past mappings, lookup codes.

Every problem a user can fix is raised as InputError with a message they can act on.
"""
import csv
import io
import json
import logging
import re
from dataclasses import dataclass, field

import sqlglot
from sqlglot import exp
from sqlglot.errors import SqlglotError

# Tried in order; the first dialect that finds a table with columns wins.
DDL_DIALECTS = ["databricks", "snowflake", "postgres", "tsql", "oracle", "mysql", "bigquery", None]
# sqlglot logs a warning for each statement a dialect cannot read; we try the next one instead.
logging.getLogger("sqlglot").setLevel(logging.ERROR)

SCHEMA_HEADERS = {
    "name": {"column", "column_name", "name", "field", "field_name"},
    "type": {"type", "data_type", "datatype", "column_type"},
    "nullable": {"nullable", "is_nullable", "null"},
    "required": {"required", "not_null", "mandatory"},
    "description": {"description", "comment", "remarks", "business_name"},
    "table": {"table", "table_name"},
    "schema": {"schema", "schema_name", "table_schema"},
}
NO = {"n", "no", "false", "0", "not null"}
MAX_TABLES = 12
YES = {"y", "yes", "true", "1", "x"}


class InputError(ValueError):
    """The uploaded files cannot be used as they are."""


@dataclass
class File:
    name: str
    data: bytes

    @property
    def text(self) -> str:
        try:
            return self.data.decode("utf-8-sig")
        except UnicodeDecodeError:
            return self.data.decode("cp1252", errors="replace")

    @property
    def stem(self) -> str:
        return re.sub(r"\W+", "_", re.sub(r"\.\w+$", "", self.name)).strip("_").upper() or "TABLE"

    @property
    def is_csv(self) -> bool:
        return self.name.lower().endswith(".csv")


@dataclass
class Column:
    name: str
    data_type: str
    nullable: bool = True
    description: str = ""
    identity: bool = False
    table: str = ""   # alias of a joined table; empty for the main one
    near: str = ""    # what a row of its table is, when there are several tables

    @property
    def key(self) -> str:
        """How the spec names this column."""
        return f"{self.table}.{self.name}" if self.table else self.name


@dataclass
class Table:
    name: str
    columns: list[Column] = field(default_factory=list)
    primary: list[str] = field(default_factory=list)
    foreign: list[tuple[list[str], str, list[str]]] = field(default_factory=list)   # columns, table, its columns

    def find(self, name: str) -> Column | None:
        return next((c for c in self.columns if c.name.upper() == name.upper()), None)


@dataclass
class PastMapping:
    project: str
    source: str
    target: str
    rule: str | None = None


@dataclass
class Reference:
    """A lookup file: the code column, then the value column."""
    table: str
    code_column: str
    value_column: str
    codes: set[str]


def read_tables(files: list[File], label: str) -> list[Table]:
    """Every table in the files."""
    tables: list[Table] = []
    for file in files:
        for t in _tables_from_csv(file, label) if file.is_csv else _tables_from_ddl(file, label):
            if any(t.name.upper() == x.name.upper() for x in tables):
                raise InputError(f"{label} {file.name} has the table {t.name}, which was already given.")
            _check_columns(t, file, label)
            tables.append(t)
    if len(tables) > MAX_TABLES:
        raise InputError(f"There are {len(tables)} source tables. Upload up to {MAX_TABLES}.")
    return tables


def read_table(file: File, label: str) -> Table:
    tables = _tables_from_csv(file, label) if file.is_csv else _tables_from_ddl(file, label)
    if len(tables) > 1:
        names = ", ".join(t.name for t in tables[:5])
        raise InputError(f"{label} {file.name} has {len(tables)} tables ({names}). "
                         "Upload one table at a time.")
    _check_columns(tables[0], file, label)
    return tables[0]


def _check_columns(table: Table, file: File, label: str) -> None:
    seen: set[str] = set()
    for c in table.columns:
        if c.name.upper() in seen:
            raise InputError(f"{label} {file.name} lists the column {c.name} twice.")
        seen.add(c.name.upper())


def _tables_from_ddl(file: File, label: str) -> list[Table]:
    for dialect in DDL_DIALECTS:
        try:
            statements = sqlglot.parse(file.text, read=dialect)
        except SqlglotError:
            continue
        tables = [t for s in statements if isinstance(s, exp.Create) and (t := _table(s))]
        if tables:
            _add_comments(tables, statements)
            return tables
    raise InputError(f"{label} {file.name} has no CREATE TABLE statement that can be read.")


def _table(create: exp.Create) -> Table | None:
    schema = create.this
    if create.kind != "TABLE" or not isinstance(schema, exp.Schema):
        return None
    keys = {i.name.upper() for pk in schema.expressions for i in _primary_key(pk)}
    columns, primary, foreign = [], [i.name for pk in schema.expressions for i in _primary_key(pk)], []
    for c in schema.expressions:
        foreign += _foreign_key(c)
        if not isinstance(c, exp.ColumnDef):
            continue
        kinds = [k.kind for k in c.constraints]
        if any(isinstance(k, exp.PrimaryKeyColumnConstraint) for k in kinds):
            primary.append(c.name)
        kind = c.args.get("kind")
        data_type = kind.sql("databricks").upper() if kind else "STRING"
        required = c.name.upper() in keys or any(
            isinstance(k, exp.PrimaryKeyColumnConstraint)
            or (isinstance(k, exp.NotNullColumnConstraint) and not k.args.get("allow_null"))
            for k in kinds)
        comment = next((k.name for k in kinds if isinstance(k, exp.CommentColumnConstraint)), "")
        identity = "SERIAL" in data_type or any(isinstance(k, (
            exp.GeneratedAsIdentityColumnConstraint, exp.AutoIncrementColumnConstraint))
            for k in kinds)
        columns.append(Column(c.name, data_type, not required, comment, identity))
    name = ".".join(p.name for p in schema.this.parts)
    return Table(name, columns, primary, foreign) if columns else None


def _foreign_key(node: exp.Expression) -> list[tuple[list[str], str, list[str]]]:
    """FOREIGN KEY (a) REFERENCES t (b), or a column's own REFERENCES t (b)."""
    out = []
    for ref in node.find_all(exp.Reference):
        there = ref.this.this if isinstance(ref.this, exp.Schema) else ref.this
        if not isinstance(there, exp.Table):
            continue
        columns = [i.name for i in ref.this.expressions] if isinstance(ref.this, exp.Schema) else []
        key = ref.find_ancestor(exp.ForeignKey)
        own = [i.name for i in key.expressions] if key else [node.name] if isinstance(node, exp.ColumnDef) else []
        if own:
            out.append((own, ".".join(p.name for p in there.parts), columns))
    return out


def _primary_key(node: exp.Expression) -> list[exp.Expression]:
    """Columns of a table-level PRIMARY KEY, with or without a constraint name."""
    pk = node if isinstance(node, exp.PrimaryKey) else (
        node.find(exp.PrimaryKey) if isinstance(node, exp.Constraint) else None)
    return pk.expressions if pk else []


def _add_comments(tables: list[Table], statements: list) -> None:
    """COMMENT ON COLUMN t.c IS '...' (Postgres, Oracle, Snowflake)."""
    for s in statements:
        if not isinstance(s, exp.Comment) or s.args.get("kind") != "COLUMN":
            continue
        for t in tables:
            if s.this.table.upper() == t.name.split(".")[-1].upper():
                for c in t.columns:
                    if c.name.upper() == s.this.name.upper():
                        c.description = s.expression.name


def _rows(file: File, label: str) -> tuple[list[str], list[list[str]]]:
    try:
        sample = file.text[:4096]
        try:
            dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
        except csv.Error:
            dialect = csv.excel
        rows = [r for r in csv.reader(io.StringIO(file.text), dialect) if any(v.strip() for v in r)]
    except csv.Error as e:
        raise InputError(f"{label} {file.name} is not a valid CSV file: {e}.") from e
    if not rows:
        raise InputError(f"{label} {file.name} is empty.")
    return [h.strip() for h in rows[0]], rows[1:]


def _tables_from_csv(file: File, label: str) -> list[Table]:
    head, rows = _rows(file, label)
    keys = [re.sub(r"\W+", "_", h.lower()) for h in head]
    at = {k: next((i for i, h in enumerate(keys) if h in names), None)
          for k, names in SCHEMA_HEADERS.items()}
    if at["name"] is None or at["type"] is None:
        raise InputError(f"{label} {file.name} needs the columns 'column_name' and 'data_type'.")

    def cell(row: list[str], key: str) -> str:
        i = at[key]
        return row[i].strip() if i is not None and i < len(row) else ""

    tables: dict[str, Table] = {}
    for row in rows:
        if not cell(row, "name"):
            continue
        name = ".".join(p for p in (cell(row, "schema"), cell(row, "table")) if p) or file.stem
        optional = (cell(row, "nullable").lower() not in NO
                    and cell(row, "required").lower() not in YES)
        tables.setdefault(name, Table(name)).columns.append(Column(
            cell(row, "name"), _type(cell(row, "type"), label, file), optional,
            cell(row, "description")))
    if not tables:
        raise InputError(f"{label} {file.name} lists no columns.")
    return list(tables.values())


def _type(text: str, label: str, file: File) -> str:
    try:
        return data_type(text)
    except InputError as e:
        raise InputError(f"{label} {file.name} has an {e}") from e


def data_type(text: str) -> str:
    """Normalise a type. It ends up inside SQL, so it must parse as a type."""
    for dialect in DDL_DIALECTS:
        try:
            return exp.DataType.build(text or "STRING", dialect=dialect).sql("databricks").upper()
        except (SqlglotError, ValueError):
            continue
    raise InputError(f"unknown data type: {text[:40]!r}.")


def read_sample(file: File, limit: int) -> dict[str, list[str]]:
    """Values by column name, spaces kept: the profiler counts them."""
    head, rows = _rows(file, "Sample file")
    rows = rows[:limit]
    return {h: [r[i] if i < len(r) else "" for r in rows] for i, h in enumerate(head) if h}


def match_samples(files: list[File], tables: list[Table], limit: int) -> dict[str, dict[str, list[str]]]:
    """Give each sample file to the table whose columns it has. Values by table name and column name."""
    read = []
    for file in files:
        sample = {h.upper(): v for h, v in read_sample(file, limit).items()}
        fits = sorted(((sum(c.name.upper() in sample for c in t.columns) / max(len(sample), 1)
                        + .3 * (_plain(t.name) in _plain(file.stem) or _plain(file.stem) in _plain(t.name)), n)
                       for n, t in enumerate(tables) if any(c.name.upper() in sample for c in t.columns)),
                      key=lambda f: -f[0])
        if not fits:
            where = tables[0].name if len(tables) == 1 else "any source table"
            raise InputError(f"Sample file {file.name} has none of the columns in {where}. "
                             "Its first row must be the column names.")
        read.append((fits, file, sample))
    out: dict[str, dict[str, list[str]]] = {}
    names: dict[str, str] = {}
    for fits, file, sample in sorted(read, key=lambda r: -r[0][0][0]):   # the surest file first
        n = next((n for score, n in fits if tables[n].name not in out and score >= .5), None)
        if n is None and tables[fits[0][1]].name in out:
            table = tables[fits[0][1]].name
            raise InputError(f"Sample files {names[table]} and {file.name} both look like rows of {table}. "
                             "Upload one file per table.")
        table = tables[fits[0][1] if n is None else n]
        names[table.name] = file.name
        out[table.name] = {c.name: sample[c.name.upper()] for c in table.columns if c.name.upper() in sample}
    return out


def _plain(name: str) -> str:
    return re.sub(r"[\W_]+", "", name.split(".")[-1]).upper()


def read_history(file: File) -> list[PastMapping]:
    if file.is_csv:
        head, rows = _rows(file, "Past mappings")
        entries = [dict(zip([h.lower() for h in head], r, strict=False)) for r in rows]
    else:
        try:
            data = json.loads(file.text)
        except json.JSONDecodeError as e:
            raise InputError(f"Past mappings {file.name} is not valid JSON: {e}.") from e
        entries = data.get("entries", data.get("mappings")) if isinstance(data, dict) else data
        if not isinstance(entries, list) or not all(isinstance(e, dict) for e in entries):
            raise InputError(f"Past mappings {file.name} must be a list of mappings.")

    def pick(e: dict, *names: str) -> str:
        value = next((e[n] for n in names if e.get(n)), "")
        return str(value[0] if isinstance(value, list) else value).strip()

    out = [PastMapping(pick(e, "project") or file.name, pick(e, "source", "source_column", "source_columns"),
                       pick(e, "target", "target_column"), pick(e, "rule", "expression") or None)
           for e in entries]
    out = [p for p in out if p.source and p.target]
    if not out:
        raise InputError(f"Past mappings {file.name} needs 'source' and 'target' columns.")
    return out


def read_reference_rows(file: File) -> tuple[list[str], list[list[str]]]:
    """Column names and trimmed rows of a lookup file."""
    head, rows = _rows(file, "Lookup file")
    if len(head) < 2:
        raise InputError(f"Lookup file {file.name} needs two columns: code and value.")
    return head, [[r[i].strip() if i < len(r) else "" for i in range(len(head))] for r in rows]


def read_reference(file: File, table: str | None) -> Reference:
    head, rows = read_reference_rows(file)
    table = (table or f"REF.{file.stem}").strip()
    if not re.fullmatch(r"\w+(\.\w+){0,2}", table):
        raise InputError("Lookup table must look like SCHEMA.TABLE.")
    return Reference(table, head[0], head[1], {r[0] for r in rows if r[0]})
