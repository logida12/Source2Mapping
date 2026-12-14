"""Sign-in, roles, history and two people working on one job."""
import sys

import pytest
from fastapi.testclient import TestClient

from app import reset_password
from app.main import app
from app.services import auth
from app.storage.store import store
from tests.conftest import ADMIN, signed_in
from tests.test_api import _start_job

admin = signed_in()
TEMP, OWN = "temporary-word-77", "orchard-velvet-19"


@pytest.fixture(autouse=True)
def _no_pause():
    auth._fails.clear()


def person(username: str, role: str) -> TestClient:
    """A user with this role who has chosen their own password."""
    if not store.find_user(username):
        body = {"username": username, "name": username.title(), "role": role, "password": TEMP}
        assert admin.post("/v1/users", json=body).status_code == 201
        client = signed_in(username, TEMP)
        r = client.post("/v1/auth/password", json={"current": TEMP, "new": OWN})
        assert r.status_code == 200, r.text
        return client
    return signed_in(username, OWN)


def test_every_route_needs_a_session():
    out = TestClient(app)
    tried = 0
    for path, methods in app.openapi()["paths"].items():
        if path.startswith("/v1/auth/"):
            continue
        for method in methods:
            url = path.replace("{job_id}", "job-00000000").replace("{username}", "ana")
            assert out.request(method, url).status_code == 401, (method, path)
            tried += 1
    assert tried > 14


# The lowest role each change needs. A new route that is missing here fails the test.
NEEDS = {
    ("get", "/v1/connections/{name}/tables"): "reviewer", ("post", "/v1/mapping-jobs"): "reviewer", ("delete", "/v1/mapping-jobs/{job_id}"): "releaser",
    ("post", "/v1/mapping-jobs/{job_id}/samples"): "reviewer", ("put", "/v1/specs/{job_id}/review"): "reviewer",
    ("post", "/v1/specs/{job_id}/reviews"): "reviewer", ("post", "/v1/specs/{job_id}/validation-runs"): "reviewer",
    ("post", "/v1/deployments"): "releaser", ("post", "/v1/library"): "reviewer",
    ("get", "/v1/users"): "admin", ("post", "/v1/users"): "admin", ("patch", "/v1/users/{username}"): "admin",
}


def test_roles():
    people = {"viewer": person("vic", "viewer"), "reviewer": person("rae", "reviewer"),
              "releaser": person("lee", "releaser")}
    order = [*people, "admin"]
    routes = [(m, p) for p, ms in app.openapi()["paths"].items() if not p.startswith("/v1/auth/") for m in ms]
    assert {r for r in routes if r[0] != "get"} <= set(NEEDS)
    for method, path in routes:
        url = path.replace("{job_id}", "job-00000000").replace("{username}", "nobody")
        for role, client in people.items():
            refused = client.request(method, url).status_code == 403
            assert refused == (order.index(role) < order.index(NEEDS.get((method, path), "viewer"))), (role, method, path)


def test_setup_works_once():
    assert TestClient(app).post("/v1/auth/setup", json={**ADMIN, "username": "eve"}).status_code == 409


def test_wrong_passwords_give_one_answer_then_a_pause():
    out = TestClient(app)
    tries = [out.post("/v1/auth/login", json={"username": u, "password": "x"}) for u in ("ana", "nobody")]
    assert [r.status_code for r in tries] == [401, 401] and tries[0].json() == tries[1].json()
    for _ in range(4):
        out.post("/v1/auth/login", json={"username": "ANA", "password": "x"})
    good = {"username": "ana", "password": ADMIN["password"]}
    assert out.post("/v1/auth/login", json=good).status_code == 429
    auth._fails.clear()
    assert out.post("/v1/auth/login", json=good).status_code == 200


def test_temporary_password_must_be_replaced():
    admin.post("/v1/users", json={"username": "tam", "name": "Tam", "role": "viewer", "password": TEMP})
    client = signed_in("tam", TEMP)
    assert client.get("/v1/mapping-jobs").status_code == 403
    for current, new in ((TEMP, TEMP), (TEMP, "short"), (TEMP, "tam-tam-tam-tam"), ("wrong", OWN)):
        assert client.post("/v1/auth/password", json={"current": current, "new": new}).status_code == 400
    assert client.post("/v1/auth/password", json={"current": TEMP, "new": OWN}).status_code == 200
    assert client.get("/v1/mapping-jobs").status_code == 200


def test_removing_access_ends_the_session():
    client = person("gil", "reviewer")
    assert admin.patch("/v1/users/gil", json={"role": "viewer"}).json()["role"] == "viewer"
    assert client.post("/v1/library", json={"entries": []}).status_code == 403   # at once, without signing in again
    admin.patch("/v1/users/gil", json={"active": False})
    assert client.get("/v1/library").status_code == 401
    assert client.post("/v1/auth/login", json={"username": "gil", "password": OWN}).status_code == 401
    for change in ({"active": False}, {"role": "viewer"}, {"password": OWN}):
        assert admin.patch("/v1/users/ana", json=change).status_code == 400   # an admin cannot lock themselves out


def test_sign_out_and_secrets():
    client = person("rae", "reviewer")
    token = client.cookies[auth.COOKIE]
    data = store.path.read_bytes()
    assert token.encode() not in data and OWN.encode() not in data
    assert client.post("/v1/auth/logout").status_code == 204
    client.cookies.set(auth.COOKIE, token)
    assert client.get("/v1/library").status_code == 401
    assert "scrypt" not in admin.get("/v1/users").text


def test_other_sites_cannot_send_changes():
    r = admin.post("/v1/library", json={"entries": []}, headers={"Origin": "http://evil.example"})
    assert r.status_code == 403
    assert admin.post("/v1/library", json={"entries": []}, headers={"Origin": "http://testserver"}).status_code == 200


def test_history_names_the_person_not_the_browser():
    jid, rae = _start_job(), person("rae", "reviewer")
    mappings = admin.get(f"/v1/specs/{jid}").json()["mappings"]
    first, second = mappings[1], mappings[2]
    first.update(status="approved", reviewer_decision="approve", reviewed_by="Somebody Else")
    second.update(status="rejected", reviewer_decision="reject", reviewer_comment="Not needed")
    assert rae.put(f"/v1/specs/{jid}/review", json={"mappings": mappings, "revision": 0}).json()["revision"] == 1
    review = admin.get(f"/v1/mapping-jobs/{jid}").json()["review"]
    assert [m["reviewed_by"] for m in review[:4]] == [None, "Rae", "Rae", None]

    first.update(status="recommended", reviewer_decision=None)
    admin.put(f"/v1/specs/{jid}/review", json={"mappings": mappings, "revision": 1})
    review = admin.get(f"/v1/mapping-jobs/{jid}").json()["review"]
    assert (review[1]["reviewed_by"], review[2]["reviewed_by"]) == (None, "Rae")   # untouched ones keep their name
    events = rae.get("/v1/history", params={"job_id": jid}).json()
    assert [(e["name"], e["action"], e["target"]) for e in events] == [
        ("Ana Admin", "mapping.reopened", first["target_column"]),
        ("Rae", "mapping.rejected", second["target_column"]),
        ("Rae", "mapping.approved", first["target_column"]),
        ("Ana Admin", "job.started", None)]
    assert events[1]["detail"] == "Not needed"

    admin.delete(f"/v1/mapping-jobs/{jid}")
    kept = admin.get("/v1/history", params={"job_id": jid}).json()
    assert kept[0]["action"] == "job.deleted" and len(kept) == 5 and "DIM_CUSTOMER" in kept[0]["mapping"]


def test_accounts_in_history_are_for_admins():
    assert any(e["action"].startswith("user.") for e in admin.get("/v1/history").json())
    assert not any(e["action"].startswith("user.") for e in person("vic", "viewer").get("/v1/history").json())


def test_two_reviewers_cannot_overwrite_each_other():
    jid, rae = _start_job(), person("rae", "reviewer")
    mappings = admin.get(f"/v1/specs/{jid}").json()["mappings"]
    mappings[1].update(status="approved", reviewer_decision="approve")
    assert rae.put(f"/v1/specs/{jid}/review", json={"mappings": mappings, "revision": 0}).status_code == 200
    late = admin.put(f"/v1/specs/{jid}/review", json={"mappings": mappings, "revision": 0})
    assert late.status_code == 409 and late.json()["detail"].startswith("Rae changed this job")
    assert admin.post(f"/v1/specs/{jid}/reviews", json={"decisions": {}, "revision": 0}).status_code == 409


def test_reset_on_the_server(monkeypatch, capsys):
    person("lee", "releaser")
    monkeypatch.setattr(sys, "argv", ["reset", "lee"])
    reset_password.main()
    password = capsys.readouterr().out.split(": ")[1].split("\n")[0]
    client = signed_in("lee", password)
    assert client.get("/v1/auth/me").json()["user"]["must_change"]
    assert client.post("/v1/auth/password", json={"current": password, "new": OWN}).status_code == 200
