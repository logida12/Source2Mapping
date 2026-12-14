"""Get back in when no admin can sign in. Run on the server:

    docker compose exec rainai python -m app.reset_password USERNAME
"""
import secrets
import sys

from app.services import auth
from app.storage.store import store


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit("Usage: python -m app.reset_password USERNAME")
    found = store.find_user(sys.argv[1])
    if not found:
        sys.exit(f"No user called {sys.argv[1]}. Users: {', '.join(u.username for u in store.list_users()) or 'none'}")
    user, password = found[0], secrets.token_urlsafe(12)
    auth.set_password(user, password, must_change=True)
    store.update_user(user.model_copy(update={"active": True}))
    store.log(user, "user.password", target=user.username, detail="Reset on the server")
    print(f"Temporary password for {user.username}: {password}\nThey choose a new one when they sign in.")


if __name__ == "__main__":
    main()
