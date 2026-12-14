from fastapi import APIRouter

from app.models.api import LibraryAddRequest
from app.storage.store import store

router = APIRouter()


@router.get("")
def list_library() -> dict:
    """Saved mappings used as evidence in future jobs."""
    return {"entries": store.list_library()}


@router.post("")
def add_to_library(req: LibraryAddRequest) -> dict:
    added = store.add_library(req.entries)
    return {"added": added, "entries": store.list_library()}
