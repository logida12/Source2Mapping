"""Jobs, deployment runs, the library, users and history, kept in one SQLite file in the data folder.

Uploaded files are not kept. A job holds the spec, which has column profiles but no rows.
"""
import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

from app.agent.joins import needed, undecided
from app.config import settings
from app.models.accounts import Event, User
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
CREATE TABLE IF NOT EXISTS users (
  username TEXT PRIMARY KEY COLLATE NOCASE, name TEXT NOT NULL, role TEXT NOT NULL, password TEXT NOT NULL,
  active INTEGER NOT NULL, must_change INTEGER NOT NULL, created_at TEXT NOT NULL, last_login TEXT
);
CREATE TABLE IF NOT EXISTS sessions (
  token TEXT PRIMARY KEY, username TEXT NOT NULL COLLATE NOCASE REFERENCES users ON DELETE CASCADE,
  expires INTEGER NOT NULL
);
-- Only ever added to. No link to jobs, so the history of a deleted job stays.
CREATE TABLE IF NOT EXISTS events (
  id INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT NOT NULL, username TEXT NOT NULL, name TEXT NOT NULL,
  action TEXT NOT NULL, job_id TEXT, mapping TEXT, target TEXT, detail TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS events_by_job ON events (job_id, id);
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
        mappings, joins = job.review or job.spec.mappings, job.joins or job.spec.joins
        with self._open() as db:
            db.execute(
                """INSERT INTO jobs VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                   ON CONFLICT (job_id) DO UPDATE SET updated_at = excluded.updated_at, total = excluded.total,
                     to_review = excluded.to_review, data = excluded.data""",
                (job.job_id, now, now, job.spec.source_table, job.spec.target_table,
                 len(mappings) + len(needed(joins, mappings)),
                 sum(m.status in {"review", "gap"} for m in mappings) + len(undecided(joins, mappings)),
                 job.model_dump_json()))

    def get_job(self, job_id: str) -> Job | None:
        with self._open() as db:
            row = db.execute("SELECT data FROM jobs WHERE job_id = ?", (job_id,)).fetchone()
        return Job.model_validate_json(row["data"]) if row else None

    def list_jobs(self, limit: int = 50) -> list[JobSummary]:
        with self._open() as db:
            rows = db.execute("""SELECT job_id, created_at, updated_at, source_table, target_table, total, to_review,
                                   max(0, COALESCE(json_array_length(data, '$.spec.source_tables'), 0) - 1) AS joined,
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

    # ----- Users and sessions -----
    @staticmethod
    def _user(row: sqlite3.Row) -> User:
        return User(**{k: row[k] for k in User.model_fields})

    def add_user(self, user: User, password: str) -> bool:
        """False when the username is taken."""
        with self._open() as db:
            return db.execute("INSERT OR IGNORE INTO users VALUES (?, ?, ?, ?, ?, ?, ?, NULL)",
                              (user.username, user.name, user.role, password, user.active, user.must_change,
                               user.created_at)).rowcount > 0

    def list_users(self) -> list[User]:
        with self._open() as db:
            return [self._user(r) for r in db.execute("SELECT * FROM users ORDER BY name COLLATE NOCASE")]

    def find_user(self, username: str) -> tuple[User, str] | None:
        """The user and their password hash."""
        with self._open() as db:
            row = db.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
        return (self._user(row), row["password"]) if row else None

    def update_user(self, user: User) -> None:
        with self._open() as db:
            db.execute("UPDATE users SET name = ?, role = ?, active = ? WHERE username = ?",
                       (user.name, user.role, user.active, user.username))

    def set_password(self, username: str, password: str, must_change: bool) -> None:
        with self._open() as db:
            db.execute("UPDATE users SET password = ?, must_change = ? WHERE username = ?",
                       (password, must_change, username))

    def signed_in(self, username: str) -> None:
        with self._open() as db:
            db.execute("UPDATE users SET last_login = ? WHERE username = ?",
                       (datetime.now(UTC).isoformat(timespec="seconds"), username))

    def add_session(self, token: str, username: str, expires: int) -> None:
        with self._open() as db:
            db.execute("DELETE FROM sessions WHERE expires < ?", (int(datetime.now(UTC).timestamp()),))
            db.execute("INSERT INTO sessions VALUES (?, ?, ?)", (token, username, expires))

    def session_user(self, token: str, now: int) -> User | None:
        with self._open() as db:
            row = db.execute("""SELECT u.* FROM sessions s JOIN users u ON u.username = s.username
                                WHERE s.token = ? AND s.expires > ? AND u.active""", (token, now)).fetchone()
        return self._user(row) if row else None

    def end_session(self, token: str) -> None:
        with self._open() as db:
            db.execute("DELETE FROM sessions WHERE token = ?", (token,))

    def end_sessions(self, username: str) -> None:
        with self._open() as db:
            db.execute("DELETE FROM sessions WHERE username = ?", (username,))

    # ----- History -----
    def log(self, user: User, action: str, job: Job | None = None, target: str | None = None, detail: str = "") -> None:
        self.log_many(user, [(action, target, detail)], job)

    def log_many(self, user: User, events: list[tuple[str, str | None, str]], job: Job | None = None) -> None:
        now = datetime.now(UTC).isoformat(timespec="seconds")
        mapping = f"{job.spec.source_table} → {job.spec.target_table}" if job and job.spec else None
        with self._open() as db:
            db.executemany("""INSERT INTO events (at, username, name, action, job_id, mapping, target, detail)
                              VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                           [(now, user.username, user.name, action, job.job_id if job else None, mapping, target, detail)
                            for action, target, detail in events])

    def list_events(self, job_id: str | None, before: int | None, limit: int, accounts: bool) -> list[Event]:
        """Newest first. `accounts` includes sign-ins and account changes."""
        with self._open() as db:
            rows = db.execute("""SELECT * FROM events WHERE (:job IS NULL OR job_id = :job)
                                   AND (:before IS NULL OR id < :before) AND (:accounts OR action NOT LIKE 'user.%')
                                 ORDER BY id DESC LIMIT :limit""",
                              {"job": job_id, "before": before, "accounts": accounts, "limit": limit}).fetchall()
        return [Event(**dict(r)) for r in rows]


store = Store(settings.data_dir / "rainai.db")
