"""Test load: run the generated SQL on the sample rows in a throwaway in-memory DuckDB.

Each column is tried first, to find the rows it fails on and say why. Those rows are left out, then the
generated INSERT runs on the rest into a table with the target's types, lengths and required columns.
Messages name rows by number. They quote a value only when none of its source columns is personal data.
"""
import re
import time
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from threading import Timer

import duckdb
import sqlglot
from sqlglot import exp
from sqlglot.errors import SqlglotError

from app.agent.types import family, length
from app.models.api import Job
from app.models.spec import Mapping
from app.services.samples import Sample

SECONDS = 20
PREVIEW_ROWS = 10
SOURCE, LOOKUP, TARGET, ROW = "__source", "__lookup", "__target", "__row"
# Bad data, as opposed to SQL that cannot run at all.
BAD_DATA = (duckdb.ConversionException, duckdb.OutOfRangeException, duckdb.InvalidInputException)


class CannotTest(Exception):
    """The load could not be tried. `needs` names the file that would fix it."""

    def __init__(self, reason: str, needs: list[str] | None = None) -> None:
        super().__init__(reason)
        self.needs = needs or []


class BrokenSql(Exception):
    """The SQL can never run, whatever the rows."""


@dataclass
class Result:
    rows_read: int
    rows_loaded: int
    rows_rejected: int
    rows_written: int   # differs from rows_loaded when a join repeats rows
    duration_s: float
    checks: list[dict] = field(default_factory=list)
    preview: dict = field(default_factory=dict)


def run(job: Job, sample: Sample | None) -> Result:
    spec = job.spec
    if not job.sql:
        raise CannotTest("Generate the SQL first.")
    if job.problems:
        raise CannotTest("The SQL has syntax errors.")
    used = [m for m in spec.mappings if m.expression and m.rule_type != "generated"
            and m.status in {"approved", "recommended"}]
    joins = list(dict.fromkeys(j for m in used for j in m.joins))
    needs = [name for name, missing in (("source_sample", not (sample and any(sample.columns.values()))),
                                        ("reference", bool(joins) and not (sample and sample.lookup))) if missing]
    if needs:
        what = " and ".join({"source_sample": "sample rows", "reference": "the lookup file"}[n] for n in needs)
        raise CannotTest(f"Add {what} to test the load. Uploaded rows are only kept until the app restarts.", needs)
    return _Load(job, sample, used, joins).run()


class _Load:
    def __init__(self, job: Job, sample: Sample, used: list[Mapping], joins: list[str]) -> None:
        self.spec, self.sql, self.sample, self.used = job.spec, job.sql, sample, used
        self.dialect = job.spec.dialect
        self.tables = {job.spec.source_table.upper(): SOURCE}
        for join in joins:
            table = sqlglot.parse_one(f"SELECT 1 FROM x {join}", read=self.dialect).find(exp.Join).this
            self.tables[_table_name(table)] = LOOKUP
        self.joins = " ".join(joins)
        self.rows = len(next(iter(sample.columns.values())))
        self.checks: list[dict] = []

    def run(self) -> Result:
        started = time.monotonic()
        # No files, no network, no extensions: reviewers can type any SQL.
        self.db = duckdb.connect(":memory:", config={
            "enable_external_access": "false", "autoinstall_known_extensions": "false",
            "autoload_known_extensions": "false", "memory_limit": "512MB", "threads": "2"})
        self.db.execute("SET TimeZone = 'UTC'")
        self.db.execute("SET lock_configuration = true")
        timer = Timer(SECONDS, self.db.interrupt)
        timer.start()
        try:
            return self._run(started)
        except duckdb.InterruptException as e:
            raise CannotTest(f"The test load took longer than {SECONDS} seconds and was stopped.") from e
        except duckdb.OutOfMemoryException as e:
            raise CannotTest("The test load needs more memory than it is allowed.") from e
        finally:
            timer.cancel()
            self.db.close()

    def _run(self, started: float) -> Result:
        self._fill_tables()
        targets = {c.name: c for c in self.spec.target_columns}
        bad: set[int] = set()
        emptied: list[str] = []
        uncast: list[str] = []
        for m in self.used:
            t = targets[m.target_column]
            failed, values = self._try_column(m)
            if family(m.target_type) not in {"string", "other"} and self._returns_text(m):
                uncast.append(m.target_column)
            reasons = {f"cannot be converted to {m.target_type}": failed}
            if not t.nullable:
                reasons["are empty, but the column is required"] = {r for r, v in values if v is None}
            size = length(m.target_type)
            if size:
                reasons[f"are longer than {m.target_type}"] = {
                    r for r, v in values if v is not None and len(str(v).rstrip(" ")) > size}
            for reason, rows in reasons.items():
                if rows:
                    bad |= rows
                    self._fail(m, reason, rows)
            reads = self._reads(m)
            if reads:
                lost = {r for r, v in values if v is None and any(self._raw(c, r).strip() for c in reads)}
                if lost and t.nullable:
                    emptied.append(f"{m.target_column} ({_count(len(lost))})")

        missing = [c.name for c in self.spec.target_columns
                   if not c.nullable and not c.identity and c.name not in {m.target_column for m in self.used}]
        loaded = 0 if missing else self.rows - len(bad)
        written = self._insert(bad) if loaded else 0
        result = Result(self.rows, loaded, self.rows - loaded, written, round(time.monotonic() - started, 2),
                        preview=self._preview() if written else {"columns": [], "rows": []})
        self._summarise(result, missing)
        if uncast:
            self._check("Explicit types", "Target", "Warning", f"These return text for a column that is not text: "
                        f"{', '.join(uncast)}. Add a CAST, as some databases refuse this.")
        if emptied:
            self._check("Values that became empty", "Data", "Info",
                        f"The source has a value but the target is empty: {', '.join(emptied)}. Check this is intended.")
        result.checks = self.checks
        return result

    # ----- Tables -----
    def _fill_tables(self) -> None:
        self.db.execute("CREATE SEQUENCE __identity")
        unread = []
        columns, values = [f"{ROW} INTEGER"], [list(range(1, self.rows + 1))]
        for name, profile in self.spec.source_profile.items():
            kind = _duck_type(profile.data_type)
            texts = [v if v != "" else None for v in self.sample.columns.get(name, [""] * self.rows)]
            if kind != "VARCHAR":
                typed = self.db.execute(f"SELECT TRY_CAST(v AS {kind}) FROM (SELECT unnest(?::VARCHAR[]) AS v)",
                                        [texts]).fetchall()
                typed = [r[0] for r in typed]
                wrong = sum(a is not None and b is None for a, b in zip(texts, typed, strict=True))
                if wrong:
                    unread.append(f"{name} ({_count(wrong)} not {profile.data_type})")
                texts = typed
            columns.append(f"{_quote(name)} {kind}")
            values.append(texts)
        self.db.execute(f"CREATE TABLE {SOURCE} ({', '.join(columns)})")
        marks = ", ".join("?" * len(columns))
        self.db.executemany(f"INSERT INTO {SOURCE} VALUES ({marks})", list(zip(*values, strict=True)))
        if unread:
            self._check("Sample matches the source types", "Source", "Warning",
                        f"These values were left empty for the test: {', '.join(unread)}.")

        if LOOKUP in self.tables.values():
            look = self.sample.lookup
            names = ", ".join(f"{_quote(c)} VARCHAR" for c in look.columns)
            self.db.execute(f"CREATE TABLE {LOOKUP} ({names})")
            if look.rows:
                self.db.executemany(f"INSERT INTO {LOOKUP} VALUES ({', '.join('?' * len(look.columns))})", look.rows)

        parts = []
        for c in self.spec.target_columns:
            size, name = length(c.data_type), _quote(c.name)
            parts.append(f"{name} {_duck_type(c.data_type)}"
                         + (" DEFAULT nextval('__identity')" if c.identity else "" if c.nullable else " NOT NULL")
                         + (f" CHECK (length(rtrim({name})) <= {size})" if size else ""))
        self.db.execute(f"CREATE TABLE {TARGET} ({', '.join(parts)})")

    # ----- Columns -----
    def _try_column(self, m: Mapping) -> tuple[set[int], list[tuple]]:
        """Rows the column's SQL fails on, and (row, value) for the others."""
        select = self._translate(f"SELECT src.{ROW}, CAST({m.expression} AS {m.target_type}) "
                                 f"FROM {self.spec.source_table} src {self.joins}", m)
        failed: set[int] = set()
        values: list[tuple] = []

        def read(low: int, high: int) -> None:
            # Narrow down to the failing rows by halves.
            rows = f"(SELECT * FROM {SOURCE} WHERE {ROW} BETWEEN {low} AND {high})"
            try:
                part = select.replace(f"FROM {SOURCE} AS src", f"FROM {rows} AS src", 1)
                values.extend(self.db.execute(part).fetchall())
            except BAD_DATA:
                if low == high:
                    failed.add(low)
                    return
                middle = (low + high) // 2
                read(low, middle)
                read(middle + 1, high)

        try:
            read(1, self.rows)
        except duckdb.BinderException as e:
            if "Referenced" in str(e) or "does not have a column" in str(e):   # an unknown column or table alias
                name = re.search(r'(?:column|named|table) "([^"]+)"', str(e))
                raise BrokenSql(f"{m.target_column} uses {name[1] if name else 'a column'}, which is not in {self.spec.source_table}.") from e
            if "cast" in str(e):
                # DuckDB could guess, but it compares '7' > 50000 as text, which gives wrong answers.
                raise CannotTest(f"{m.target_column} mixes text with another type. Add a CAST, such as "
                                 "CAST(src.COLUMN AS DECIMAL(18, 2)), so it can be tested.") from e
            raise CannotTest(f"The test database cannot run the SQL for {m.target_column}. "
                             "It may still work in your database.") from e
        except (duckdb.CatalogException, duckdb.NotImplementedException, duckdb.PermissionException,
                duckdb.ParserException) as e:
            raise CannotTest(f"{m.target_column} uses a function or table that the test database does not have.") from e
        return failed, values

    def _translate(self, sql: str, m: Mapping | None = None) -> str:
        """The job's dialect to DuckDB, reading from the test tables."""
        try:
            tree = sqlglot.parse_one(sql, read=self.dialect)
        except SqlglotError as e:
            raise CannotTest(f"The SQL{f' for {m.target_column}' if m else ''} cannot be read.") from e
        if isinstance(tree, exp.Insert):
            tree.this.set("this", exp.to_table(TARGET)) if isinstance(tree.this, exp.Schema) \
                else tree.set("this", exp.to_table(TARGET))
        for table in list(tree.find_all(exp.Table)):
            test = self.tables.get(_table_name(table))
            if test:
                table.set("this", exp.to_identifier(test))
                table.set("db", None)
                table.set("catalog", None)
        for call in list(tree.find_all(exp.Anonymous)):
            kind = {"TRY_TO_DATE": "DATE", "TRY_TO_TIMESTAMP": "TIMESTAMP"}.get(call.name.upper())
            if kind and call.expressions:
                strict = call.sql(self.dialect).split("(", 1)[1]
                text = sqlglot.transpile(f"TO_{kind}({strict}", read=self.dialect, write="duckdb")[0]
                text = text.replace("STRPTIME(", "TRY_STRPTIME(").replace("CAST(", "TRY_CAST(")
                call.replace(sqlglot.parse_one(text, read="duckdb"))
        return tree.sql("duckdb")

    def _reads(self, m: Mapping) -> list[str]:
        """Source columns the SQL reads now. A reviewer may have changed it since the agent chose its source."""
        names = {c.upper(): c for c in self.spec.source_profile}
        tree = sqlglot.parse_one(m.expression, read=self.dialect)
        found = {names[c.name.upper()] for c in tree.find_all(exp.Column)
                 if c.name.upper() in names and c.table.lower() in {"", "src"}}
        return sorted(found) or (m.source_columns if "ref." in m.expression.lower() else [])

    def _returns_text(self, m: Mapping) -> bool:
        select = self._translate(f"SELECT {m.expression} FROM {self.spec.source_table} src {self.joins}", m)
        return str(self.db.execute(f"DESCRIBE {select}").fetchone()[1]) == "VARCHAR"

    def _raw(self, column: str, row: int) -> str:
        values = self.sample.columns.get(column)
        return values[row - 1] if values else ""

    # ----- The real statement -----
    def _insert(self, bad: set[int]) -> int:
        if bad:
            self.db.execute(f"DELETE FROM {SOURCE} WHERE list_contains(?::INTEGER[], {ROW})", [sorted(bad)])
        try:
            self.db.execute(self._translate(self.sql))
        except duckdb.InterruptException:
            raise
        except duckdb.Error as e:
            raise CannotTest("Each column works alone, but the test database could not run the whole statement.") from e
        return self.db.execute(f"SELECT count(*) FROM {TARGET}").fetchone()[0]

    def _preview(self) -> dict:
        found = self.db.execute(f"SELECT * FROM {TARGET} LIMIT {PREVIEW_ROWS}")
        columns = [d[0] for d in found.description]
        return {"columns": columns, "rows": [dict(zip(columns, map(_show, r), strict=True)) for r in found.fetchall()]}

    # ----- Results -----
    def _check(self, name: str, scope: str, res: str, detail: str) -> None:
        self.checks.append({"name": name, "scope": scope, "res": res, "detail": detail})

    def _fail(self, m: Mapping, reason: str, rows: set[int]) -> None:
        first = sorted(rows)[:3]
        where = f"row {first[0]}" if len(rows) == 1 else \
            f"rows {', '.join(map(str, first))}" + (" and more" if len(rows) > 3 else "")
        reads = self._reads(m)
        personal = m.pii or any(p and p.pii_class for p in map(self.spec.source_profile.get, reads))
        shown = "" if personal or not reads or "empty" in reason else \
            ", such as " + ", ".join(repr(self._raw(c, first[0])[:40]) for c in reads)
        fix = " Use TRY_CAST or TRY_TO_DATE to load them as empty." if "converted" in reason else ""
        n = len(rows)
        text = reason if n > 1 else reason.replace("are ", "is ", 1)
        kind = "required" if "empty" in reason else "too long" if "longer" in reason else "conversion"
        self._check(f"{m.target_column}: {kind}", "Data", "Fail", f"{m.target_column}: {_count(n, 'value')} {text}{shown} ({where}).{fix}")

    def _summarise(self, r: Result, missing: list[str]) -> None:
        if missing:
            detail = f"No row can load: {', '.join(missing)} is required and has no rule."
        elif r.rows_rejected:
            detail = f"{r.rows_loaded:,} of {r.rows_read:,} rows load. One bad row can stop a real load, so fix these first."
        else:
            detail = f"All {r.rows_read:,} sample rows load."
        self._check("Test load", "Data", "Fail" if r.rows_rejected else "Pass", detail)
        if r.rows_loaded and r.rows_written != r.rows_loaded:
            self._check("Row count", "Data", "Fail", f"{r.rows_loaded:,} rows became {r.rows_written:,}. "
                        "The lookup file lists a code more than once, so rows are repeated.")
        elif r.rows_loaded:
            self._check("Row count", "Data", "Pass", f"{r.rows_loaded:,} rows in, {r.rows_written:,} rows out.")


def _table_name(table: exp.Table) -> str:
    return ".".join(p.name for p in table.parts).upper()


def _quote(name: str) -> str:
    return exp.to_identifier(name, quoted=True).sql("duckdb")


def _duck_type(data_type: str) -> str:
    kind = family(data_type)
    if kind == "string":
        return "VARCHAR"
    if "SERIAL" in data_type.upper():
        return "BIGINT"
    if kind == "timestamp":
        return "TIMESTAMP"
    try:
        return exp.DataType.build(data_type, dialect="databricks").sql("duckdb")
    except (SqlglotError, ValueError):
        return "VARCHAR"


def _count(n: int, what: str = "row") -> str:
    return f"{n:,} {what}{'' if n == 1 else 's'}"


def _show(value: object) -> object:
    if isinstance(value, datetime):
        return value.isoformat(sep=" ", timespec="seconds")
    if isinstance(value, (date, Decimal)):
        return str(value)
    return value if isinstance(value, (str, int, float, bool, type(None))) else str(value)
