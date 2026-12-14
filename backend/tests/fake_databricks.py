"""A stand-in for a Databricks SQL warehouse: the same API, with DuckDB running the SQL.

It shows that our requests, statements and error handling fit together. It is not Databricks: run
`python -m app.check_databricks` against a real workspace before relying on a connection.

As a server, for trying the UI: python -m tests.fake_databricks 9000
"""
import base64
import csv
import json
import re
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Lock
from urllib.parse import parse_qs

import duckdb
import httpx
import sqlglot

from app.agent.inputs import File, Table, read_tables
from app.services.source import _column_list

SAMPLES = Path(__file__).parents[2] / "samples" / "retail_orders"
TOKEN = "fake-token"


class Warehouse:
    def __init__(self) -> None:
        self.db = duckdb.connect()
        self.tables: dict[str, tuple[Table, str, str]] = {}   # catalog.schema.table -> columns, DDL, format
        self.versions: dict[str, int] = {}
        self.statements: list[str] = []       # everything that was asked to run
        self.answers: dict[str, dict] = {}
        self.fail: dict[str, str] = {}        # pattern -> error message
        self.hook = None                      # called with (method, path, statement) before a request is handled
        self.polls = 0                        # how often a statement is still running when asked
        self.chunk = 1000
        self.lock = Lock()

    # ----- Setting up -----
    def create(self, full: str, ddl: str, rows: list[list] | None = None, form: str = "DELTA") -> None:
        catalog, schema, name = full.split(".")
        table = read_tables([File("t.sql", _column_list(ddl).encode())], "Table")[0]
        if catalog not in {r[0] for r in self.db.execute("SELECT database_name FROM duckdb_databases()").fetchall()}:
            self.db.execute(f"ATTACH ':memory:' AS {catalog}")
        self.db.execute(f"CREATE SCHEMA IF NOT EXISTS {catalog}.{schema}")
        self.db.execute(f"DROP TABLE IF EXISTS {full}")
        self.db.execute(f"CREATE OR REPLACE SEQUENCE {catalog}.{schema}.{name}_seq")
        columns = []
        for c in table.columns:
            kind = sqlglot.exp.DataType.build(c.data_type, dialect="databricks").sql("duckdb")
            size = re.match(r"(?:VAR)?CHAR\((\d+)\)", c.data_type)
            columns.append(f'"{c.name}" {kind}' + (" NOT NULL" if not c.nullable and not c.identity else "")
                           + (f" CHECK (length(\"{c.name}\") <= {size[1]})" if size and rows is None else "")
                           + (f" DEFAULT nextval('{catalog}.{schema}.{name}_seq')" if c.identity else ""))
        self.db.execute(f"CREATE TABLE {full} ({', '.join(columns)})")
        if rows:
            self.db.executemany(f"INSERT INTO {full} VALUES ({', '.join('?' * len(columns))})", rows)
        self.tables[full.lower()] = (table, ddl, form)
        self.versions[full.lower()] = 0

    def count(self, full: str) -> int:
        return self.db.execute(f"SELECT count(*) FROM {full}").fetchone()[0]

    def left_over(self) -> list[str]:
        names = self.db.execute("SELECT table_name FROM duckdb_tables()").fetchall()
        return [n for n, in names if n.startswith("_rainai")]

    # ----- The API -----
    def handle(self, method: str, path: str, headers: dict, body: bytes) -> tuple[int, dict]:
        with self.lock:
            if path == "/oidc/v1/token":
                user = base64.b64decode(headers.get("authorization", " ").split(" ")[1]).decode()
                asked = {k: v[0] for k, v in parse_qs(body.decode()).items()}
                if user != "robot:robot-secret" or asked != {"grant_type": "client_credentials", "scope": "all-apis"}:
                    return 401, {"error": "invalid_client"}
                return 200, {"access_token": TOKEN, "expires_in": 3600}
            if headers.get("authorization") != f"Bearer {TOKEN}":
                return 403, {"message": "Invalid access token."}
            data = json.loads(body or b"{}")
            if self.hook:
                self.hook(method, path, data.get("statement", ""))
            if method == "POST" and path == "/api/2.0/sql/statements":
                return self._submit(data)
            key, *rest = path.removeprefix("/api/2.0/sql/statements/").split("/")
            if key not in self.answers:
                return 404, {"message": "not found"}
            answer = self.answers[key]
            if rest == ["cancel"]:
                answer["left"], answer["final"] = 0, {"status": {"state": "CANCELED"}}
                return 200, {}
            if rest[:1] == ["result"]:
                return 200, {"data_array": answer["chunks"][int(rest[2])]}
            return 200, self._now(key)

    def _submit(self, data: dict) -> tuple[int, dict]:
        if data.get("warehouse_id") != "wh1":
            return 404, {"message": "warehouse not found"}
        assert data["wait_timeout"] == "0s" or 5 <= int(data["wait_timeout"][:-1]) <= 50   # as documented
        key = f"s{len(self.answers)}"
        self.statements.append(data["statement"])
        self.answers[key] = {"left": self.polls, "run": lambda: self._run(key, data)}
        if data["wait_timeout"] != "0s" and not self.polls:
            return 200, self._now(key)
        return 200, {"statement_id": key, "status": {"state": "PENDING"}}

    def _now(self, key: str) -> dict:
        answer = self.answers[key]
        if answer["left"] > 0:
            answer["left"] -= 1
            return {"statement_id": key, "status": {"state": "RUNNING"}}
        if "final" not in answer:
            answer["final"] = answer["run"]()
        return {"statement_id": key} | answer["final"]

    def _run(self, key: str, data: dict) -> dict:
        sql, params = data["statement"], {p["name"]: p["value"] for p in data.get("parameters", [])}
        wrong = next((m for p, m in self.fail.items() if re.search(p, sql)), None)
        if wrong:
            return {"status": {"state": "FAILED", "error": {"error_code": "BAD_REQUEST", "message": wrong}}}
        try:
            names, rows = self._execute(sql, params, data.get("catalog"))
        except (duckdb.Error, sqlglot.errors.SqlglotError) as e:
            return {"status": {"state": "FAILED", "error": {"error_code": "BAD_REQUEST", "message": str(e)}}}
        limit = data.get("row_limit") or len(rows)
        cut, rows = len(rows) > limit, rows[:limit]
        chunks = [rows[i:i + self.chunk] for i in range(0, len(rows), self.chunk)] or [[]]
        self.answers[key]["chunks"] = chunks
        return {"status": {"state": "SUCCEEDED"}, "result": {"data_array": chunks[0]},
                "manifest": {"schema": {"columns": [{"name": n} for n in names]},
                             "total_chunk_count": len(chunks), "truncated": cut}}

    def _execute(self, sql: str, params: dict, catalog: str | None) -> tuple[list[str], list[list]]:
        plain = sql.replace("`", "")
        if m := re.match(r"SELECT .* FROM (\w+)\.information_schema\.(\w+)", plain):
            return self._metadata(plain, m[1], m[2], params)
        if m := re.match(r"SHOW CREATE TABLE (\S+)", plain):
            return ["createtab_stmt"], [[self.tables[m[1].lower()][1]]]
        if m := re.match(r"DESCRIBE HISTORY (\S+)", plain):
            return ["version", "operation"], [[str(self.versions[m[1].lower()]), "WRITE"]]
        if catalog:
            self.db.execute(f"USE {catalog}")
        if m := re.match(r"INSERT (INTO|OVERWRITE TABLE) (\S+)", plain):
            return self._insert(sql, m[1] != "INTO", m[2])
        sql = sql.replace("SELECT explode(from_json(:keys, 'array<string>'))", "SELECT k FROM wanted")
        if "keys" in params:
            self.db.execute("CREATE OR REPLACE TEMP TABLE wanted AS SELECT unnest(?::VARCHAR[]) AS k",
                            [json.loads(params["keys"])])
        done = self.db.execute(sqlglot.transpile(sql, read="databricks", write="duckdb")[0])
        rows = done.fetchall()
        return [d[0] for d in done.description], [[None if v is None else str(v) for v in r] for r in rows]

    def _insert(self, sql: str, replace: bool, target: str) -> tuple[list[str], list[list]]:
        self.db.execute("BEGIN")
        try:
            if replace:
                self.db.execute(f"DELETE FROM {target}")
            text = sql.replace("INSERT OVERWRITE TABLE", "INSERT INTO")
            n = self.db.execute(sqlglot.transpile(text, read="databricks", write="duckdb")[0]).fetchone()[0]
            self.db.execute("COMMIT")
        except duckdb.Error:
            self.db.execute("ROLLBACK")
            raise
        self.versions[target.lower()] = self.versions.get(target.lower(), 0) + 1
        return ["num_affected_rows", "num_inserted_rows"], [[str(n), str(n)]]

    def _metadata(self, sql: str, catalog: str, view: str, params: dict) -> tuple[list[str], list[list]]:
        mine = {k: v for k, v in self.tables.items() if k.startswith(catalog.lower() + ".")}
        if params:
            wanted = [params["schema"].lower(), params["name"].lower()]
            mine = {k: v for k, v in mine.items() if k.split(".")[1:] == wanted}
        if view == "columns":   # identity and defaults are not reported here, as in Databricks
            return ["column_name", "full_data_type", "is_nullable", "comment"], [
                [c.name.lower(), c.data_type.lower(), "YES" if c.nullable else "NO", c.description or None]
                for t, _, _ in mine.values() for c in t.columns]
        if "table_type" in sql:
            return ["table_type", "data_source_format"], [["MANAGED", f] for _, _, f in mine.values()]
        return ["table_schema", "table_name", "comment"], [[*k.split(".")[1:], None] for k in sorted(mine)]

    def transport(self) -> httpx.MockTransport:
        def answer(r: httpx.Request) -> httpx.Response:
            headers = {k.lower(): v for k, v in r.headers.items()}
            status, data = self.handle(r.method, r.url.path, headers, r.read())
            return httpx.Response(status, json=data)
        return httpx.MockTransport(answer)


def retail() -> Warehouse:
    """The retail_orders sample: sources in the catalog raw, empty targets in dev and test."""
    w = Warehouse()
    for statement in (SAMPLES / "source_schema.sql").read_text().split(";"):
        if m := re.search(r"CREATE TABLE (\w+)\.(\w+)", statement):
            with (SAMPLES / f"{m[2].lower()}.csv").open(newline="") as f:
                rows = [[v or None for v in r] for r in list(csv.reader(f))[1:]]
            full = f"raw.{m[1].lower()}.{m[2].lower()}"
            w.create(full, statement.replace(f"{m[1]}.{m[2]}", full), rows)
    target = (SAMPLES / "target_schema.sql").read_text()
    for catalog in ("dev", "test"):
        w.create(f"{catalog}.dw.fact_order", target.replace("DW.FACT_ORDER", f"{catalog}.dw.fact_order"))
    return w


def serve(port: int) -> None:
    warehouse = retail()

    class Handler(BaseHTTPRequestHandler):
        def _answer(self) -> None:
            body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            headers = {k.lower(): v for k, v in self.headers.items()}
            status, data = warehouse.handle(self.command, self.path, headers, body)
            out = json.dumps(data).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(out)))
            self.end_headers()
            self.wfile.write(out)
        do_GET = do_POST = _answer

        def log_message(self, *args: object) -> None:
            pass

    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()


if __name__ == "__main__":
    serve(int(sys.argv[1]))
