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
    r = client.post(f"/v1/specs/{jid}/reviews", json={"decisions": {
        "MASKED_SSN": {"decision": "approve", "comment": None},
        "CUSTOMER_CATEGORY": {"decision": "reject", "comment": "not needed"},
        "RISK_CATEGORY": {"decision": "edit", "expression": "'LOW'"}}, "include_recommended": True})
    review = r.json()
    assert "INSERT INTO DW.DIM_CUSTOMER" in review["sql"]
    assert "'LOW' AS RISK_CATEGORY" in review["sql"]
    assert "AS CUSTOMER_CATEGORY" not in review["sql"]
    assert review["problems"] == []
    val = client.post(f"/v1/specs/{jid}/validation-runs").json()
    assert val["passed"] and val["simulated"]
    assert {"id", "name", "scope", "res", "detail"} <= val["checks"][0].keys()
    run = client.post("/v1/deployments", json={"job_id": jid, "env": "DEV"}).json()
    assert run["passed"] and run["simulated"] and run["rows_written"] == 0
    assert run["preview"] == {"columns": [], "rows": []}
    assert client.post("/v1/deployments", json={"job_id": jid, "env": "PROD"}).status_code == 400


def test_bad_expression_is_reported():
    jid = _start_job()["job_id"]
    r = client.post(f"/v1/specs/{jid}/reviews", json={"decisions": {
        "RISK_CATEGORY": {"decision": "edit", "expression": "CASE WHEN ("}}})
    assert r.json()["problems"]


def test_missing_required_column_fails_validation():
    jid = _start_job()["job_id"]
    val = client.post(f"/v1/specs/{jid}/validation-runs").json()
    assert not val["passed"]
    assert "RISK_CATEGORY" in val["checks"][0]["detail"]


def test_connections_are_names():
    assert all(isinstance(c, str) for c in client.get("/v1/connections").json()["connections"])


def test_library_dedupes():
    entry = {"source_column": "CUST_ID", "target_column": "CUSTOMER_ID", "rule": "src.CUST_ID", "project": "p"}
    assert client.post("/v1/library", json={"entries": [entry]}).json()["added"] == 1
    assert client.post("/v1/library", json={"entries": [entry]}).json()["added"] == 0
