from fastapi import APIRouter

router = APIRouter()


@router.get("")
def list_connections() -> dict:
    """Named database connections (names only, never credentials)."""
    return {"connections": ["crm_prod_readonly"]}
