"""Sign-in, sessions and roles. Passwords are stored as salted scrypt hashes, session tokens as SHA-256."""
import hashlib
import hmac
import secrets
import time
from collections.abc import Callable
from datetime import UTC, datetime
from threading import Lock
from typing import Annotated

from fastapi import Depends, HTTPException, Request, Response

from app.config import settings
from app.models.accounts import RANK, Role, User
from app.storage.store import store

COOKIE = "rainai_session"
MIN_LENGTH = 12
TRIES, WAIT = 5, 60   # wrong passwords before a pause, and its length in seconds
N, R, P = 2**15, 8, 3


class AuthError(ValueError):
    """Something the person can correct."""


# ----- Passwords -----
def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    return f"scrypt${N}${R}${P}${salt.hex()}${_scrypt(password, salt, N, R, P).hex()}"


def verify_password(password: str, stored: str) -> bool:
    _, n, r, p, salt, digest = stored.split("$")
    return hmac.compare_digest(_scrypt(password, bytes.fromhex(salt), int(n), int(r), int(p)), bytes.fromhex(digest))


def _scrypt(password: str, salt: bytes, n: int, r: int, p: int) -> bytes:
    return hashlib.scrypt(password.encode(), salt=salt, n=n, r=r, p=p, maxmem=256 * n * r)


def check_new_password(password: str, username: str) -> None:
    if len(password) < MIN_LENGTH:
        raise AuthError(f"Use at least {MIN_LENGTH} characters.")
    if username.lower() in password.lower() or len(set(password)) < 5 or "password" in password.lower():
        raise AuthError("That password is too easy to guess. Try a few unrelated words.")


_DUMMY = hash_password(secrets.token_hex(16))
_fails: dict[str, tuple[int, float]] = {}
_lock = Lock()


# ----- Accounts -----
def add_user(username: str, name: str, role: Role, password: str, must_change: bool) -> User:
    check_new_password(password, username)
    user = User(username=username, name=name, role=role, must_change=must_change,
                created_at=datetime.now(UTC).isoformat(timespec="seconds"))
    if not store.add_user(user, hash_password(password)):
        raise AuthError(f"The username {username} is taken.")
    return user


def setup(username: str, name: str, password: str) -> User:
    """Create the first admin. Only possible while there are no users."""
    with _lock:
        if store.list_users():
            raise HTTPException(409, "The app is already set up. Sign in instead.")
        return add_user(username, name, "admin", password, must_change=False)


def set_password(user: User, password: str, must_change: bool) -> None:
    """Also signs the user out everywhere."""
    check_new_password(password, user.username)
    store.set_password(user.username, hash_password(password), must_change)
    store.end_sessions(user.username)


def check_password(username: str, password: str) -> User:
    key = username.lower()
    with _lock:
        count, until = _fails.get(key, (0, 0.0))
        if until > time.monotonic():
            raise HTTPException(429, "Too many wrong passwords. Wait a minute, then try again.")
        # Count the try before checking it, so parallel guesses cannot slip past the limit.
        if len(_fails) > 10_000:
            _fails.clear()
        count = 1 if count >= TRIES else count + 1
        _fails[key] = (count, time.monotonic() + WAIT if count >= TRIES else 0.0)
    found = store.find_user(username)
    # Check a password even for an unknown user, so the answer takes as long either way.
    right = verify_password(password, found[1] if found else _DUMMY)
    if not found or not right or not found[0].active:
        raise HTTPException(401, "The username or password is wrong.")
    with _lock:
        _fails.pop(key, None)
    return found[0]


# ----- Sessions -----
def _digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def start_session(user: User, response: Response) -> None:
    token = secrets.token_urlsafe(32)
    seconds = settings.session_hours * 3600
    store.add_session(_digest(token), user.username, int(time.time()) + seconds)
    response.set_cookie(COOKIE, token, max_age=seconds, httponly=True, samesite="strict", secure=settings.cookie_secure)


def end_session(request: Request) -> None:
    if token := request.cookies.get(COOKIE):
        store.end_session(_digest(token))


def session_user(request: Request) -> User | None:
    token = request.cookies.get(COOKIE)
    return store.session_user(_digest(token), int(time.time())) if token else None


def any_session(request: Request) -> User:
    """Signed in, even if a temporary password still has to be replaced."""
    user = session_user(request)
    if not user:
        raise HTTPException(401, "Sign in to continue.")
    return user


def at_least(role: Role) -> Callable[..., User]:
    def check(user: Annotated[User, Depends(any_session)]) -> User:
        if user.must_change:
            raise HTTPException(403, "Choose a new password first.")
        if RANK[user.role] < RANK[role]:
            raise HTTPException(403, "Your role does not allow this. Ask an admin.")
        return user
    return check


viewer = at_least("viewer")
Viewer = Annotated[User, Depends(viewer)]
Reviewer = Annotated[User, Depends(at_least("reviewer"))]
Releaser = Annotated[User, Depends(at_least("releaser"))]
Admin = Annotated[User, Depends(at_least("admin"))]
