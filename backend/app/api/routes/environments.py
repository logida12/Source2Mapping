from fastapi import APIRouter

from app.services.deploy import environments

router = APIRouter()


@router.get("")
def list_environments() -> dict:
    """Where a job can be deployed. `live` ones load a real table; the others are simulated."""
    return {"environments": environments()}
