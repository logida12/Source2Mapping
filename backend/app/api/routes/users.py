"""User accounts. Admins only."""
from fastapi import APIRouter, HTTPException

from app.models.accounts import NewUserRequest, UpdateUserRequest, User
from app.services import auth
from app.storage.store import store

router = APIRouter()


@router.get("")
def list_users(_: auth.Admin) -> list[User]:
    return store.list_users()


@router.post("", status_code=201)
def add_user(req: NewUserRequest, admin: auth.Admin) -> User:
    """Add a user with a temporary password, which they replace when they first sign in."""
    try:
        user = auth.add_user(req.username, req.name, req.role, req.password, must_change=True)
    except auth.AuthError as e:
        raise HTTPException(400, str(e)) from e
    store.log(admin, "user.added", target=user.username, detail=f"Role: {user.role}")
    return user


@router.patch("/{username}")
def update_user(username: str, req: UpdateUserRequest, admin: auth.Admin) -> User:
    found = store.find_user(username)
    if not found:
        raise HTTPException(404, "User not found")
    old = found[0]
    # Also keeps at least one admin, as nobody can remove their own access.
    if old.username == admin.username and (req.active is False or req.password or req.role not in {None, old.role}):
        raise HTTPException(400, "You cannot change your own role, access or password here.")
    if req.password:
        try:
            auth.set_password(old, req.password, must_change=True)
        except auth.AuthError as e:
            raise HTTPException(400, str(e)) from e
        store.log(admin, "user.password", target=old.username, detail="Set a temporary password")
    new = old.model_copy(update=req.model_dump(include={"name", "role", "active"}, exclude_none=True))
    store.update_user(new)
    if old.active and not new.active:
        store.end_sessions(new.username)
    changes = [f"{k}: {getattr(old, k)} to {getattr(new, k)}" for k in ("name", "role")
               if getattr(old, k) != getattr(new, k)]
    if old.active != new.active:
        changes.append("access restored" if new.active else "access removed")
    if changes:
        store.log(admin, "user.changed", target=new.username, detail=", ".join(changes))
    return store.find_user(username)[0]
