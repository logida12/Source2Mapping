"""Run SQL on a Databricks SQL warehouse, through the SQL Statement Execution API.

Sign-in details come from the environment only. They are never stored, logged or sent to the browser.
"""
import re
import time
from dataclasses import dataclass, field
from threading import Lock
from typing import Self
from urllib.parse import urlsplit

import httpx

from app.config import settings

NAME = "Databricks"
WAIT = 30                 # seconds one request waits for the answer before we ask again
DONE = {"SUCCEEDED", "FAILED", "CANCELED", "CLOSED"}
MAX_BYTES = 20 * 1024 * 1024   # Databricks refuses answers above 25 MiB
LOCAL = {"localhost", "127.0.0.1"}


class DatabaseError(Exception):
    """Databricks refused or failed the request. The message is safe to show."""


class Unknown(DatabaseError):
    """Contact was lost, so the statement may or may not have run."""


@dataclass
class Result:
    columns: list[str] = field(default_factory=list)
    rows: list[list[str | None]] = field(default_factory=list)   # every value as text
    truncated: bool = False

    def one(self) -> str | None:
        return self.rows[0][0] if self.rows else None

    def dicts(self) -> list[dict[str, str | None]]:
        names = [c.lower() for c in self.columns]
        return [dict(zip(names, r, strict=True)) for r in self.rows]


def problem() -> str:
    """What is missing from the settings; empty when there is nothing to fix."""
    s = settings
    if not any([s.databricks_host, s.databricks_warehouse_id, s.databricks_token, s.databricks_client_id,
                s.databricks_client_secret]):
        return ""
    if not s.databricks_host:
        return "RAINAI_DATABRICKS_HOST is missing."
    url = urlsplit(_host())
    if not url.hostname or (url.scheme != "https" and url.hostname not in LOCAL):
        return "RAINAI_DATABRICKS_HOST must look like https://adb-123.azuredatabricks.net."
    if not s.databricks_warehouse_id:
        return "RAINAI_DATABRICKS_WAREHOUSE_ID is missing."
    if not s.databricks_token and not (s.databricks_client_id and s.databricks_client_secret):
        return "Set RAINAI_DATABRICKS_TOKEN, or both RAINAI_DATABRICKS_CLIENT_ID and RAINAI_DATABRICKS_CLIENT_SECRET."
    if s.databricks_dev_catalog and s.databricks_dev_catalog.lower() == (s.databricks_test_catalog or "").lower():
        return "RAINAI_DATABRICKS_DEV_CATALOG and RAINAI_DATABRICKS_TEST_CATALOG must differ."
    return ""


def ready() -> bool:
    return bool(settings.databricks_host) and not problem()


def _host() -> str:
    host = (settings.databricks_host or "").strip().rstrip("/")
    host = host if "://" in host else f"https://{host}"
    url = urlsplit(host)   # people paste the address of the page they are on
    return f"{url.scheme}://{url.netloc}"


def quote(name: str) -> str:
    """`cat`.`schema`.`table`, whatever the parts contain."""
    return ".".join(f"`{p.replace('`', '``')}`" for p in name.split("."))


def literal_free(message: str) -> str:
    """The first line of a Databricks error, without the data value it may quote."""
    line = next((x.strip() for x in message.splitlines() if x.strip()), "Databricks gave no reason.")
    line = re.sub(r"\b([Vv]alue) ('.*'|\".*\"|\S+) (of the type|of type|cannot|is out|with)", r"\1 \3", line)
    return re.sub(r"\s*SQLSTATE: \w+$", "", line)[:400]


class Databricks:
    transport: httpx.BaseTransport | None = None   # replaced in tests
    poll = 1.0

    def __init__(self) -> None:
        if not ready():
            raise DatabaseError(problem() or "No Databricks connection is set up.")
        self.warehouse = settings.databricks_warehouse_id.strip().rstrip("/").split("/")[-1]   # an HTTP path also works
        self.http = httpx.Client(base_url=_host(), timeout=httpx.Timeout(WAIT + 30, connect=15),
                                 transport=self.transport, follow_redirects=False)

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_: object) -> None:
        self.http.close()

    def run(self, sql: str, params: dict[str, str] | None = None, catalog: str | None = None,
            row_limit: int | None = None, minutes: float = 5, writes: bool = False) -> Result:
        """Run one statement and wait for it. Raises Unknown when a write may have happened unseen."""
        body = {"warehouse_id": self.warehouse, "statement": sql, "format": "JSON_ARRAY", "disposition": "INLINE",
                # A write is only submitted here, so we hold its id before it can change anything we miss.
                "wait_timeout": "0s" if writes else f"{WAIT}s", "on_wait_timeout": "CONTINUE",
                "parameters": [{"name": k, "value": v} for k, v in (params or {}).items()]}
        if catalog:
            body["catalog"] = catalog
        if row_limit:
            body |= {"row_limit": row_limit, "byte_limit": MAX_BYTES}
        deadline = time.monotonic() + minutes * 60
        answer = self._send("POST", "/api/2.0/sql/statements", body)
        where = f"/api/2.0/sql/statements/{answer['statement_id']}"
        stopped = False
        while answer["status"]["state"] not in DONE:
            if not stopped and time.monotonic() > deadline:
                stopped, deadline = True, time.monotonic() + 60
                self._quietly(f"{where}/cancel")
            elif stopped and time.monotonic() > deadline:
                raise Unknown("Databricks did not confirm that the statement stopped.")
            time.sleep(self.poll)
            answer = self._poll(where)
        state = answer["status"]["state"]
        if state == "SUCCEEDED":
            return self._result(answer, where)
        if state == "FAILED":
            raise DatabaseError(literal_free((answer["status"].get("error") or {}).get("message") or ""))
        raise DatabaseError(f"The statement ran longer than {minutes:g} minutes and was stopped." if stopped
                            else "The statement was cancelled in Databricks.")

    def _poll(self, where: str) -> dict:
        for attempt in range(6):   # asking again is always safe
            try:
                return self._send("GET", where)
            except DatabaseError:   # also an expired sign-in: the next try gets a new one
                time.sleep(self.poll * 2 ** attempt)
        raise Unknown("Contact with Databricks was lost while the statement was running.")

    def _quietly(self, path: str) -> None:
        try:
            self._send("POST", path, {})
        except DatabaseError:
            pass   # the next poll shows what happened

    def _result(self, answer: dict, where: str) -> Result:
        manifest, part = answer.get("manifest") or {}, answer.get("result") or {}
        columns = [c["name"] for c in (manifest.get("schema") or {}).get("columns") or []]
        rows = list(part.get("data_array") or [])
        for n in range(1, manifest.get("total_chunk_count") or 1):
            rows += self._poll(f"{where}/result/chunks/{n}").get("data_array") or []
        return Result(columns, rows, bool(manifest.get("truncated")))

    def _send(self, method: str, path: str, body: dict | None = None) -> dict:
        for attempt in range(4):
            try:
                r = self.http.request(method, path, json=body, headers={"Authorization": f"Bearer {self._token()}"})
            except httpx.ConnectError as e:
                raise (Unknown if method == "GET" else DatabaseError)(
                    f"Databricks cannot be reached at {self.http.base_url.host}.") from e
            except httpx.HTTPError as e:
                raise Unknown("Databricks did not answer.") from e
            if r.status_code != 429:   # 429 means it was not accepted, so sending it again is safe
                break
            time.sleep(self.poll * 2 ** attempt)
        if r.status_code in {401, 403}:
            _tokens.clear()
            raise DatabaseError("Databricks refused the sign-in. Check the token, and that it may use the warehouse.")
        if r.status_code >= 500:
            raise Unknown(f"Databricks answered with error {r.status_code}.")
        try:
            data = r.json()
        except ValueError:
            data = {}
        if r.status_code == 404:
            raise DatabaseError("Databricks does not know this warehouse. Check the host and the warehouse ID.")
        if r.status_code != 200 or not isinstance(data, dict):
            raise DatabaseError(literal_free(str(data.get("message") or "") if isinstance(data, dict) else "")
                                if data else f"Databricks answered with error {r.status_code}. Check the host.")
        return data

    def _token(self) -> str:
        s = settings
        if s.databricks_token:
            return s.databricks_token.get_secret_value()
        key = (_host(), s.databricks_client_id)
        with _lock:
            token, expires = _tokens.get(key, ("", 0))
            if time.monotonic() < expires:
                return token
            try:
                r = self.http.post("/oidc/v1/token", data={"grant_type": "client_credentials", "scope": "all-apis"},
                                   auth=(s.databricks_client_id, s.databricks_client_secret.get_secret_value()))
            except httpx.HTTPError as e:
                raise DatabaseError(f"Databricks cannot be reached at {self.http.base_url.host}.") from e
            if r.status_code != 200:
                raise DatabaseError("Databricks refused the sign-in. Check the client ID and secret.")
            data = r.json()
            _tokens[key] = (data["access_token"], time.monotonic() + max(0, int(data.get("expires_in", 3600)) - 120))
            return data["access_token"]


_tokens: dict[tuple, tuple[str, float]] = {}
_lock = Lock()
