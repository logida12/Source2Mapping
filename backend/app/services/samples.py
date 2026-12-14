"""Uploaded sample rows, held in memory for the test load. They are never written to disk."""
from collections import OrderedDict
from dataclasses import dataclass, field
from threading import Lock

from app.agent.inputs import File, InputError, read_reference_rows, read_sample
from app.config import settings
from app.models.spec import Spec

MAX_JOBS = 20   # the oldest job's rows are dropped after this many


@dataclass
class Lookup:
    columns: list[str]
    rows: list[list[str]]


@dataclass
class Sample:
    columns: dict[str, list[str]] = field(default_factory=dict)   # values by source column
    lookup: Lookup | None = None


_held: OrderedDict[str, Sample] = OrderedDict()
_lock = Lock()


def add(job_id: str, spec: Spec, rows: File | None, lookup: File | None) -> None:
    """Hold the files for a job. A file that is left out keeps the one already held."""
    old = get(job_id) or Sample()
    new = Sample(old.columns, old.lookup)
    if rows:
        by_name = {h.upper(): v for h, v in read_sample(rows, settings.profile_rows).items()}
        new.columns = {c: by_name[c.upper()] for c in spec.source_profile if c.upper() in by_name}
        if not new.columns:
            raise InputError(f"Sample file {rows.name} has none of the columns in {spec.source_table}. "
                             "Its first row must be the column names.")
    if lookup:
        new.lookup = Lookup(*read_reference_rows(lookup))
    if not new.columns and not new.lookup:
        return
    with _lock:
        _held[job_id] = new
        _held.move_to_end(job_id)
        while len(_held) > MAX_JOBS:
            _held.popitem(last=False)


def get(job_id: str) -> Sample | None:
    with _lock:
        return _held.get(job_id)


def drop(job_id: str) -> None:
    with _lock:
        _held.pop(job_id, None)
