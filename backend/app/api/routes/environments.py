from fastapi import APIRouter

from app.services.deploy import ENVIRONMENTS

router = APIRouter()


@router.get("")
def list_environments() -> dict:
    return {"environments": ENVIRONMENTS}
