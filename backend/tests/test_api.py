from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def _start_job() -> dict:
    r = client.post("/v1/mapping-jobs",
                    files={"target_schema": ("dim_customer.sql", b"CREATE TABLE ...")})
    assert r.status_code == 200
    return r.json()


def test_full_flow():
    job = _start_job()
    assert job["spec"]["summary"]["target_columns"] == 11
    jid = job["job_id"]
    assert client.get(f"/v1/specs/{jid}").status_code == 200
    r = client.post(f"/v1/specs/{jid}/reviews", json={"decisions": [
        {"target_column": "MASKED_SSN", "decision": "approved"}]})
    assert "INSERT INTO DW.DIM_CUSTOMER" in r.json()["sql"]
    assert client.post(f"/v1/specs/{jid}/validation-runs").status_code == 200
    assert client.post("/v1/deployments", json={"job_id": jid, "env": "DEV"}).json()["passed"]
    assert client.post("/v1/deployments", json={"job_id": jid, "env": "PROD"}).status_code == 400


def test_library_dedupes():
    entry = {"source": "CUST_ID", "target": "CUSTOMER_ID", "rule": "src.CUST_ID", "project": "p"}
    assert client.post("/v1/library", json={"entries": [entry]}).json()["added"] == 1
    assert client.post("/v1/library", json={"entries": [entry]}).json()["added"] == 0
