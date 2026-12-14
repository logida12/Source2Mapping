"""Deploy the generated SQL: to Databricks when an environment has a catalog, otherwise as a labelled simulation.

A real load never writes to the target before its result is checked. The SELECT fills a staging table, the checks
run on that, and one INSERT copies it over. Delta applies that INSERT as a whole or not at all.
"""
import hashlib
import time
import uuid
from datetime import UTC, datetime
from threading import Lock

import sqlglot
from sqlglot import exp

from app.agent.inputs import Column, InputError
from app.agent.joins import needed
from app.agent.types import family, length
from app.config import settings
from app.models.accounts import User
from app.models.api import Env, Job
from app.services import databricks, source
from app.services.databricks import DatabaseError, Databricks, Unknown, quote

# Functions that reach outside the tables of the job: other systems, files, secrets or code.
OUTSIDE = ("ai_", "http_request", "secret", "try_secret", "list_secrets", "read_files", "remote_query", "java_method",
           "reflect", "try_reflect", "vector_search", "cloud_files", "read_kafka", "external_query")
_busy: set[str] = set()
_lock = Lock()


def environments() -> list[dict]:
    live = databricks.ready()
    catalogs = {"DEV": settings.databricks_dev_catalog, "TEST": settings.databricks_test_catalog} if live else {}
    real = any(catalogs.values())   # never mix: a simulated DEV must not open the way to a real TEST
    return [{"name": n, "configured": n != "PROD" and (not real or bool(catalogs.get(n))),
             "needs_approver": n == "PROD", "live": bool(catalogs.get(n)), "catalog": catalogs.get(n) or ""}
            for n in ("DEV", "TEST", "PROD")]


def fingerprint(sql: str) -> str:
    return hashlib.sha256(sql.encode()).hexdigest()[:16]


def deploy(job: Job, env: Env, runs: list[dict], user: User, mode: str | None = None) -> dict:
    """Run the load in this environment. The rules are checked here, not only in the UI.

    Returns {"existing_rows": n} without loading when the target has rows and nobody said what to do with them.
    """
    where = next(e for e in environments() if e["name"] == env)
    if not where["configured"]:
        raise ValueError(f"{env} is not set up yet.")
    if not job.sql or job.problems:
        raise ValueError("Generate SQL without errors first.")
    if job.checks is None:
        raise ValueError("Run the checks first.")
    if any(c["res"] == "Fail" for c in job.checks):
        raise ValueError("Fix the failed checks first.")
    if env == "TEST":
        dev = [r for r in runs if r["env"] == "DEV" and r["passed"] and r["simulated"] != where["live"]]
        if not dev:
            raise ValueError("Deploy to DEV first.")
        if where["live"] and not any(r.get("sql_hash") == fingerprint(job.sql) for r in dev):
            raise ValueError("The SQL changed since the last DEV run. Deploy it to DEV again first.")
    run = {"run_id": f"{'RUN' if where['live'] else 'SIMULATED'}-{uuid.uuid4().hex[:6]}", "job_id": job.job_id,
           "env": env, "approved_by": user.name, "started_at": datetime.now(UTC).isoformat(timespec="seconds"),
           "simulated": not where["live"], "sql_hash": fingerprint(job.sql),
           "preview": {"columns": [], "rows": []}}
    if not where["live"]:
        return run | {"target_table": f"{job.spec.target_table} (simulated, no SQL was run)", "duration_s": 0,
                      "rows_written": 0, "passed": True,
                      "checks": [{"name": "Load and reconcile", "res": "Skipped",
                                  "detail": "Simulated: no database is connected for this environment."}]}
    load = _Load(job, where["catalog"], run["run_id"], mode)
    with _lock:
        if load.target.lower() in _busy:
            raise ValueError(f"{load.target} is being loaded right now. Wait for that run to finish.")
        _busy.add(load.target.lower())
    started = time.monotonic()
    try:
        with Databricks() as db:
            done = load.run(db)
    except DatabaseError as e:   # only signing in and connecting; the rest is reported as a check
        raise ValueError(str(e)) from e
    finally:
        with _lock:
            _busy.discard(load.target.lower())
    return done if "existing_rows" in done else run | done | {"duration_s": round(time.monotonic() - started, 1)}


class _Stop(Exception):
    """A check failed, so the load does not go on."""


class _Load:
    def __init__(self, job: Job, catalog: str, run_id: str, mode: str | None) -> None:
        parts = job.spec.target_table.split(".")
        if job.spec.dialect != "databricks":
            raise ValueError("This SQL is not written for Databricks.")
        if len(parts) < 2:
            raise ValueError(f"{job.spec.target_table} has no schema. Name the target table as schema.table.")
        if "." in catalog:
            raise ValueError("A catalog name cannot have a dot.")
        self.job, self.spec, self.catalog, self.mode = job, job.spec, catalog, mode
        # The environment decides the catalog, whatever the uploaded file says.
        self.target = ".".join([catalog, *parts[-2:]])
        self.stage = f"{catalog}.{parts[-2]}._rainai_{run_id.lower().replace('-', '_')}"
        self.used = [m for m in job.spec.mappings if m.expression and m.rule_type != "generated"
                     and m.status in {"approved", "recommended"}]
        self.select = _select(job)
        self.checks: list[dict] = []
        self.staged = self.writing = False

    def _check(self, name: str, res: str, detail: str) -> None:
        self.checks.append({"name": name, "res": res, "detail": detail})
        if res == "Fail":
            raise _Stop

    def run(self, db: Databricks) -> dict:
        self.db, written = db, 0
        try:
            columns = self._target()
            before = self._count(self.target)
            if before and self.mode is None:
                return {"existing_rows": before, "target_table": self.target}
            self._stage()
            staged = self._check_stage(columns, before)
            written = self._write(columns, before, staged)
        except _Stop:
            pass
        except Unknown as e:
            self._fail("Load", f"{e} " + (f"The load may or may not have finished: look at {self.target} before you "
                                          "try again." if self.writing else "Nothing was loaded."))
        except (DatabaseError, InputError) as e:
            self._fail("Load", f"{e} Nothing was loaded.")
        finally:
            self._clean()
        return {"target_table": self.target, "rows_written": written, "checks": self.checks,
                "passed": all(c["res"] != "Fail" for c in self.checks)}

    def _fail(self, name: str, detail: str) -> None:
        self.checks.append({"name": name, "res": "Fail", "detail": detail})

    def _sql(self, sql: str, **more: object) -> databricks.Result:
        return self.db.run(sql, catalog=self.catalog, minutes=settings.databricks_load_minutes, **more)

    def _count(self, table: str) -> int:
        return int(self._sql(f"SELECT count(*) FROM {quote(table)}").one() or 0)

    # ----- Before loading -----
    def _target(self) -> dict[str, Column]:
        """The target as it is now, which may differ from the file the job was started with."""
        found = source.describe(self.db, self.target)
        _, schema, name = self.target.split(".")
        kind = self._sql(f"SELECT table_type, data_source_format FROM {quote(self.catalog)}.information_schema.tables "
                         "WHERE table_schema = lower(:schema) AND table_name = lower(:name)",
                         params={"schema": schema, "name": name}).rows
        if not kind or (kind[0][1] or "").upper() not in {"DELTA", "ICEBERG"}:
            self._check("Target table", "Fail", f"{self.target} is not a Delta table, so a load that fails halfway could "
                                                "not be undone. Nothing was loaded.")
        columns = {c.name.upper(): c for c in found.table.columns}
        missing = [m.target_column for m in self.used if m.target_column.upper() not in columns]
        if missing:
            self._check("Target table", "Fail", f"{self.target} has no column {', '.join(missing)}. Nothing was loaded.")
        loaded = {m.target_column.upper() for m in self.used}
        empty = [c.name for k, c in columns.items() if found.exact and not c.nullable and not c.identity
                 and k not in loaded | found.defaults]
        if empty:
            self._check("Target table", "Fail", f"Required columns without a rule: {', '.join(empty)}. Nothing was loaded.")
        self.keys = [k for k in found.table.primary if k.upper() in loaded]
        self.keys = self.keys if len(self.keys) == len(found.table.primary) else []
        self._check("Target table", "Pass", f"{self.target} has every column this load fills.")
        return columns

    def _stage(self) -> None:
        self.staged = True   # even when the statement fails: it may have got as far as creating the table
        self._sql(f"CREATE TABLE {quote(self.stage)} AS\n{self.select}", writes=True)

    def _check_stage(self, columns: dict[str, Column], before: int) -> int:
        read, staged = self._count_source(), self._count(self.stage)
        inner = any(j.kind == "inner" for j in needed(self.spec.joins, self.used))
        if not staged:
            self._check("Row count", "Fail", "The SQL returns no rows. Nothing was loaded.")
        elif staged > read:
            self._check("Row count", "Fail", f"{read:,} source rows became {staged:,}, so a join repeats rows. "
                                             "Nothing was loaded.")
        elif staged < read:
            self._check("Row count", "Info" if inner else "Warning",
                        f"{staged:,} of {read:,} source rows" + (", as some have no match in a joined table." if inner else
                                                                 ". The source may have changed during the load."))
        else:
            self._check("Row count", "Pass", f"All {read:,} source rows.")
        self._check_values(columns)
        self._check_keys(before)
        return staged

    def _count_source(self) -> int:
        table = sqlglot.parse_one(f"SELECT 1 FROM {self.spec.source_table}", read="databricks").find(exp.Table)
        return int(self._sql(f"SELECT count(*) FROM {table.sql('databricks', identify=True)}").one() or 0)

    def _check_values(self, columns: dict[str, Column]) -> None:
        """Empty required columns and values that do not fit, counted for all columns in one pass."""
        tests = []
        for m in self.used:
            c, name = columns[m.target_column.upper()], quote(m.target_column)
            if not c.nullable:
                tests.append((f"{name} IS NULL", f"{c.name} is required but empty"))
            if length(c.data_type):
                tests.append((f"length(CAST({name} AS STRING)) > {length(c.data_type)}", f"{c.name} is too long for {c.data_type}"))
            elif family(c.data_type) not in {"string", "other"}:
                tests.append((f"{name} IS NOT NULL AND try_cast({name} AS {c.data_type}) IS NULL", f"{c.name} does not fit {c.data_type}"))
        if not tests:
            return
        counts = self._sql("SELECT " + ", ".join(f"count_if({t[0]})" for t in tests) + f" FROM {quote(self.stage)}").rows[0]
        bad = [f"{text} in {int(n):,} {'row' if int(n) == 1 else 'rows'}" for (_, text), n in zip(tests, counts, strict=True) if int(n or 0)]
        self._check("Values fit", "Fail" if bad else "Pass",
                    f"{'. '.join(bad)}. Nothing was loaded." if bad else "Types, lengths and required columns are right.")

    def _check_keys(self, before: int) -> None:
        """Databricks does not enforce primary keys, so a second load of the same rows would go unnoticed."""
        if not self.keys:
            return
        keys, what = ", ".join(quote(k) for k in self.keys), ", ".join(self.keys)
        twice = int(self._sql(f"SELECT count(*) FROM (SELECT {keys} FROM {quote(self.stage)} GROUP BY {keys} "
                              "HAVING count(*) > 1)").one() or 0)
        if twice:
            self._check("Primary key", "Fail", f"{twice:,} values of {what} come more than once. Nothing was loaded.")
        if before and self.mode == "append":
            same = " AND ".join(f"s.{quote(k)} = t.{quote(k)}" for k in self.keys)
            there = int(self._sql(f"SELECT count(*) FROM {quote(self.stage)} s WHERE EXISTS "
                                  f"(SELECT 1 FROM {quote(self.target)} t WHERE {same})").one() or 0)
            if there:
                self._check("Primary key", "Fail", f"{there:,} rows are already in {self.target}, with the same {what}. "
                                                   "Nothing was loaded.")
        self._check("Primary key", "Pass", f"{what} is different in every row.")

    # ----- Loading -----
    def _write(self, columns: dict[str, Column], before: int, staged: int) -> int:
        undo = self._version()
        names = ", ".join(quote(m.target_column) for m in self.used)
        values = ", ".join(_cast(m.target_column, columns[m.target_column.upper()]) for m in self.used)
        verb = "INSERT OVERWRITE TABLE" if self.mode == "replace" else "INSERT INTO"
        self.writing = True
        done = self._sql(f"{verb} {quote(self.target)} ({names})\nSELECT {values} FROM {quote(self.stage)}", writes=True)
        self.writing = False
        counts = (done.dicts() or [{}])[0]
        said = counts.get("num_inserted_rows") or counts.get("num_affected_rows")
        kept = 0 if self.mode == "replace" else before
        try:
            written = int(said) if said else self._count(self.target) - kept
        except DatabaseError:
            self.checks.append({"name": "Load", "res": "Warning", "detail": "The load finished, but its rows could not be counted."})
            return staged
        what = f"{written:,} rows {'replaced the' if self.mode == 'replace' else 'added to'} " + (
            f"{before:,} rows in {self.target}" if self.mode == "replace" else self.target)
        self.checks.append({"name": "Load", "res": "Pass" if written == staged else "Warning",
                            "detail": f"{what}." + ("" if written == staged else f" {staged:,} were expected.")})
        if undo is not None:
            self.checks.append({"name": "Undo", "res": "Info", "detail":
                                f"To go back: RESTORE TABLE {quote(self.target)} TO VERSION AS OF {undo}"})
        return written

    def _version(self) -> str | None:
        """The Delta version before the load, for the undo statement. Not every account may read it."""
        try:
            found = self._sql(f"DESCRIBE HISTORY {quote(self.target)} LIMIT 1").dicts()
            return found[0].get("version") if found else None
        except DatabaseError:
            return None

    def _clean(self) -> None:
        if not self.staged:
            return
        try:
            self._sql(f"DROP TABLE IF EXISTS {quote(self.stage)}")
        except DatabaseError:
            self.checks.append({"name": "Clean up", "res": "Warning", "detail":
                                f"The temporary table {self.stage} could not be removed. You can drop it."})


def _cast(name: str, c: Column) -> str:
    # CAST AS VARCHAR(n) would cut text off silently; the target refuses it instead.
    return quote(name) if family(c.data_type) in {"string", "other"} else f"CAST({quote(name)} AS {c.data_type})"


def _select(job: Job) -> str:
    """The SELECT of the generated INSERT. Refuses SQL that reads anything but this job's tables.

    People type rules by hand, and this runs with the app's rights. Those rights should be small as well.
    """
    trees = [t for t in sqlglot.parse(job.sql, read="databricks") if t]
    if len(trees) != 1 or not isinstance(trees[0], exp.Insert):
        raise ValueError("The SQL must be one INSERT statement.")
    tree, spec = trees[0], job.spec
    joins = [j for m in spec.mappings for j in m.joins]
    lookups = [sqlglot.parse_one(f"SELECT 1 FROM x {j}", read="databricks").find(exp.Join).this for j in joins]
    allowed = {t.name.upper() for t in spec.tables()} | {_name(t) for t in lookups}
    body = tree.expression
    other = sorted({_name(t) or "a function" for t in body.find_all(exp.Table)} - allowed)
    if other:
        raise ValueError(f"The SQL reads {other[0]}, which is not a table of this job.")
    for f in body.find_all(exp.Func):
        name = (f.name if isinstance(f, exp.Anonymous) else f.sql_name()).lower()
        if name.startswith(OUTSIDE):
            raise ValueError(f"The function {name} is not allowed in a deployment.")
    if body.find(exp.Into, exp.Command, exp.DDL, exp.DML):
        raise ValueError("The SQL may only read data.")
    start = job.sql.index("\n)\nSELECT\n") + 3
    return job.sql[start:].strip().rstrip(";")


def _name(t: exp.Table) -> str:
    return ".".join(p.name for p in t.parts if isinstance(p, exp.Identifier)).upper()

