from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response

from app.config import settings
from app.models.accounts import ChangePasswordRequest, LoginRequest, SetupRequest, User
from app.services import auth
from app.storage.store import store

router = APIRouter()


@router.get("/me")
def me(request: Request) -> dict:
    """Who is signed in, and whether the first admin still has to be created."""
    user = auth.session_user(request)
    return {"user": user, "setup": not user and not store.list_users()}


@router.post("/setup")
def setup(req: SetupRequest, response: Response) -> User:
    """Create the first admin."""
    try:
        user = auth.setup(req.username, req.name, req.password)
    except auth.AuthError as e:
        raise HTTPException(400, str(e)) from e
    auth.start_session(user, response)
    store.signed_in(user.username)
    store.log(user, "user.added", target=user.username, detail="First admin")
    return user


@router.post("/login")
def login(req: LoginRequest, request: Request, response: Response) -> User:
    user = auth.check_password(req.username, req.password)
    auth.end_session(request)
    auth.start_session(user, response)
    store.signed_in(user.username)
    store.log(user, "user.signed_in", target=user.username)
    return user


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response) -> None:
    auth.end_session(request)
    response.delete_cookie(auth.COOKIE, httponly=True, samesite="strict", secure=settings.cookie_secure)


@router.post("/password")
def change_password(req: ChangePasswordRequest, response: Response,
                    user: Annotated[User, Depends(auth.any_session)]) -> User:
    """Replace your own password. Your other devices are signed out."""
    try:
        auth.check_password(user.username, req.current)
    except HTTPException as e:
        if e.status_code != 401:
            raise
        # 401 would look like an ended session.
        raise HTTPException(400, "The current password is wrong.") from e
    if req.current == req.new:
        raise HTTPException(400, "Choose a password that is different from the current one.")
    try:
        auth.set_password(user, req.new, must_change=False)
    except auth.AuthError as e:
        raise HTTPException(400, str(e)) from e
    auth.start_session(user, response)
    store.log(user, "user.password", target=user.username, detail="Changed their own password")
    return user.model_copy(update={"must_change": False})
