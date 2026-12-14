from typing import Annotated

from fastapi import APIRouter, Query

from app.models.accounts import RANK, Event
from app.services import auth
from app.storage.store import store

router = APIRouter()


@router.get("")
def list_events(user: auth.Viewer, job_id: str | None = None, before: int | None = None,
                limit: Annotated[int, Query(ge=1, le=500)] = 200) -> list[Event]:
    """Who did what, newest first. Only admins see sign-ins and account changes."""
    return store.list_events(job_id, before, limit, accounts=RANK[user.role] >= RANK["admin"])
