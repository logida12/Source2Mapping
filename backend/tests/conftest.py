"""Keep test data out of the real data folder. Runs before the app is imported."""
import os
import tempfile

os.environ["RAINAI_DATA_DIR"] = tempfile.mkdtemp(prefix="rainai-test-")

from fastapi.testclient import TestClient

from app.main import app

ADMIN = {"username": "ana", "name": "Ana Admin", "password": "copper-lantern-42"}


def signed_in(username: str = ADMIN["username"], password: str = ADMIN["password"]) -> TestClient:
    """A browser of its own for this user. The first call creates the admin."""
    client = TestClient(app)
    if client.get("/v1/auth/me").json()["setup"]:
        assert client.post("/v1/auth/setup", json=ADMIN).status_code == 201
        assert client.get("/v1/mapping-jobs").status_code == 401   # creating the account does not sign you in
    assert client.post("/v1/auth/login", json={"username": username, "password": password}).status_code == 200
    return client
