"""Jobs, deployment runs and the library, kept in one SQLite file in the data folder.

Uploaded files are not kept. A job holds the spec, which has column profiles but no rows.
"""
import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

from app.config import settings
from app.models.api import Job, JobSummary, LibraryEntry

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
  job_id TEXT PRIMARY KEY, created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
  source_table TEXT NOT NULL, target_table TEXT NOT NULL, total INTEGER NOT NULL, to_review INTEGER NOT NULL,
  data TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS runs (
  id INTEGER PRIMARY KEY, job_id TEXT NOT NULL REFERENCES jobs ON DELETE CASCADE, data TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS library (
  id INTEGER PRIMARY KEY, source_column TEXT NOT NULL, target_column TEXT NOT NULL, rule TEXT, project TEXT NOT NULL,
  UNIQUE (source_column, target_column, project)
);
"""


class Store:
    def __init__(self, path: Path) -> None:
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with self._open() as db:
            db.executescript(SCHEMA)

    @contextmanager
    def _open(self) -> Iterator[sqlite3.Connection]:
        """A connection for one unit of work: saved as a whole, or not at all."""
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        try:
            with db:
                yield db
        finally:
            db.close()

    # ----- Jobs -----
    def save_job(self, job: Job) -> None:
        now = datetime.now(UTC).isoformat(timespec="milliseconds")
        mappings = job.review or job.spec.mappings
        with self._open() as db:
            db.execute(
                """INSERT INTO jobs VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                   ON CONFLICT (job_id) DO UPDATE SET updated_at = excluded.updated_at, total = excluded.total,
                     to_review = excluded.to_review, data = excluded.data""",
                (job.job_id, now, now, job.spec.source_table, job.spec.target_table, len(mappings),
                 sum(m.status in {"review", "gap"} for m in mappings), job.model_dump_json()))

    def get_job(self, job_id: str) -> Job | None:
        with self._open() as db:
            row = db.execute("SELECT data FROM jobs WHERE job_id = ?", (job_id,)).fetchone()
        return Job.model_validate_json(row["data"]) if row else None

    def list_jobs(self, limit: int = 50) -> list[JobSummary]:
        with self._open() as db:
            rows = db.execute("""SELECT job_id, created_at, updated_at, source_table, target_table, total, to_review,
                                   json_extract(data, '$.sql') IS NOT NULL AS generated,
                                   json_extract(data, '$.checks') IS NOT NULL AS checked
                                 FROM jobs ORDER BY updated_at DESC LIMIT ?""", (limit,)).fetchall()
            runs = db.execute("""SELECT DISTINCT job_id, json_extract(data, '$.env') AS env,
                                   COALESCE(json_extract(data, '$.simulated'), 0) AS simulated
                                 FROM runs WHERE json_extract(data, '$.passed')""").fetchall()
        return [JobSummary(**dict(r),
                           deployed=[e for e in ("DEV", "TEST", "PROD")
                                     if any(x["job_id"] == r["job_id"] and x["env"] == e for x in runs)],
                           simulated=any(x["job_id"] == r["job_id"] and x["simulated"] for x in runs))
                for r in rows]

    def delete_job(self, job_id: str) -> bool:
        with self._open() as db:
            return db.execute("DELETE FROM jobs WHERE job_id = ?", (job_id,)).rowcount > 0

    # ----- Deployment runs -----
    def add_run(self, job_id: str, run: dict) -> None:
        with self._open() as db:
            db.execute("INSERT INTO runs (job_id, data) VALUES (?, ?)", (job_id, json.dumps(run)))

    def list_runs(self, job_id: str) -> list[dict]:
        """Newest first."""
        with self._open() as db:
            rows = db.execute("SELECT data FROM runs WHERE job_id = ? ORDER BY id DESC", (job_id,)).fetchall()
        return [json.loads(r["data"]) for r in rows]

    # ----- Library -----
    def list_library(self) -> list[LibraryEntry]:
        with self._open() as db:
            rows = db.execute("SELECT source_column, target_column, rule, project FROM library ORDER BY id").fetchall()
        return [LibraryEntry(**dict(r)) for r in rows]

    def add_library(self, entries: list[LibraryEntry]) -> int:
        """Returns how many were new."""
        with self._open() as db:
            return sum(db.execute(
                "INSERT OR IGNORE INTO library (source_column, target_column, rule, project) VALUES (?, ?, ?, ?)",
                (e.source_column, e.target_column, e.rule, e.project)).rowcount for e in entries)


store = Store(settings.data_dir / "rainai.db")
