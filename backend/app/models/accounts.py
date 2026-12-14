"""Users, roles and the history of who did what."""
from typing import Annotated, Literal

from pydantic import BaseModel, StringConstraints

Role = Literal["viewer", "reviewer", "releaser", "admin"]
RANK: dict[str, int] = {"viewer": 0, "reviewer": 1, "releaser": 2, "admin": 3}   # each can do all the ones before

Username = Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^[A-Za-z0-9][A-Za-z0-9._@-]{1,63}$")]
PersonName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
Password = Annotated[str, StringConstraints(max_length=256)]


class User(BaseModel):
    username: str
    name: str
    role: Role
    active: bool = True
    must_change: bool = False  # signed in with a temporary password
    created_at: str
    last_login: str | None = None


class LoginRequest(BaseModel):
    username: Annotated[str, StringConstraints(strip_whitespace=True, max_length=64)]
    password: Password


class SetupRequest(BaseModel):
    username: Username
    name: PersonName
    password: Password


class NewUserRequest(SetupRequest):
    role: Role


class UpdateUserRequest(BaseModel):
    name: PersonName | None = None
    role: Role | None = None
    active: bool | None = None
    password: Password | None = None  # a temporary one; the user must replace it


class ChangePasswordRequest(BaseModel):
    current: Password
    new: Password


class Event(BaseModel):
    id: int
    at: str
    username: str
    name: str
    action: str
    job_id: str | None = None
    mapping: str | None = None  # source and target table, kept after the job is deleted
    target: str | None = None  # column, environment or user
    detail: str = ""
