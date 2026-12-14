"""Uploaded sample rows, held in memory for the test load. They are never written to disk."""
from collections import OrderedDict
from dataclasses import dataclass, field
from threading import Lock

from app.agent.inputs import Column, File, Table, match_samples, read_reference_rows
from app.agent.joins import MAIN, split
from app.agent.pipeline import JOINED_ROWS
from app.config import settings
from app.models.spec import Spec

MAX_JOBS = 20   # the oldest job's rows are dropped after this many
MAX_VALUES = 5_000_000   # or when all jobs together hold more than this


@dataclass
class Lookup:
    columns: list[str]
    rows: list[list[str]]


@dataclass
class Sample:
    columns: dict[str, list[str]] = field(default_factory=dict)   # values by source column, as named in the spec
    lookup: Lookup | None = None


_held: OrderedDict[str, Sample] = OrderedDict()
_lock = Lock()


def _split(key: str, spec: Spec) -> tuple[str, str]:
    return split(key, spec.aliases())


def add(job_id: str, spec: Spec, rows: list[File] | dict[str, dict[str, list[str]]],
        lookup: File | None) -> None:
    """Hold the rows for a job: one file per source table, or values by table and column.

    What is left out keeps the rows already held.
    """
    old = get(job_id) or Sample()
    new = Sample(old.columns, old.lookup)
    if rows:
        named = [(c, *_split(c, spec)) for c in spec.source_profile]
        tables = {t.alias: Table(t.name, [Column(name, "") for _, alias, name in named if alias == t.alias])
                  for t in spec.tables()}
        limit = JOINED_ROWS if len(tables) > 1 else settings.profile_rows
        found = rows if isinstance(rows, dict) else match_samples(rows, list(tables.values()), limit)
        fresh = {alias: found[t.name] for alias, t in tables.items() if t.name in found}
        new.columns = {c: v for c, v in old.columns.items() if _split(c, spec)[0] not in fresh}
        for key, alias, name in named:
            if name in fresh.get(alias, {}):
                values = fresh[alias][name]
                new.columns[key] = values[:settings.profile_rows] if alias == MAIN else values
    if lookup:
        new.lookup = Lookup(*read_reference_rows(lookup))
    if not new.columns and not new.lookup:
        return
    with _lock:
        _held[job_id] = new
        _held.move_to_end(job_id)
        while len(_held) > MAX_JOBS or (len(_held) > 1 and sum(map(_size, _held.values())) > MAX_VALUES):
            _held.popitem(last=False)


def _size(s: Sample) -> int:
    return sum(map(len, s.columns.values()))


def get(job_id: str) -> Sample | None:
    with _lock:
        return _held.get(job_id)


def drop(job_id: str) -> None:
    with _lock:
        _held.pop(job_id, None)
