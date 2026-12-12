from fastapi import APIRouter

from app.models.api import LibraryAddRequest
from app.storage.store import store

router = APIRouter()


@router.get("")
def list_library() -> dict:
    """Saved mappings used as evidence in future jobs."""
    return {"entries": store.library}


@router.post("")
def add_to_library(req: LibraryAddRequest) -> dict:
    existing = {(e.source_column, e.target_column, e.project) for e in store.library}
    new = [e for e in req.entries
           if (e.source_column, e.target_column, e.project) not in existing]
    store.library.extend(new)
    return {"added": len(new), "entries": store.library}
