from typing import Literal

from fastapi import APIRouter, HTTPException

from app.agent.inputs import InputError
from app.services import auth, databricks, source

router = APIRouter()


@router.get("")
def list_connections() -> dict:
    """Named database connections (names only, never credentials), and what is missing from a half-finished setup."""
    return {"connections": [databricks.NAME] if databricks.ready() else [], "problem": databricks.problem(),
            "targets": databricks.ready() and bool(source.catalogs("target"))}


@router.get("/{name}/tables")
def list_tables(name: str, _: auth.Reviewer, side: Literal["source", "target"] = "source") -> dict:
    """Tables to start a job from."""
    if name != databricks.NAME:
        raise HTTPException(404, "There is no such connection.")
    try:
        with databricks.Databricks() as db:
            return {"tables": source.list_tables(db, side)}
    except (databricks.DatabaseError, InputError) as e:
        raise HTTPException(400, str(e)) from e
