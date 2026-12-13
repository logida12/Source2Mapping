from pathlib import Path

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)
CRM = Path(__file__).resolve().parents[2] / "samples" / "crm_customer"


def _post(**files: bytes):
    return client.post("/v1/mapping-jobs", files={k: (f"{k}.{'csv' if k == 'source_sample' else 'sql'}", v)
                                                  for k, v in files.items()})


def _start_job() -> str:
    r = _post(target_schema=(CRM / "target_schema.sql").read_bytes(),
              source_schema=(CRM / "source_schema.sql").read_bytes(),
              source_sample=(CRM / "source_sample.csv").read_bytes())
    assert r.status_code == 200, r.text
    assert r.json()["spec"]["summary"]["target_columns"] == 11
    return r.json()["job_id"]


def _review(jid: str, **decisions) -> dict:
    return client.post(f"/v1/specs/{jid}/reviews", json={"decisions": decisions}).json()


def test_full_flow():
    jid = _start_job()
    assert client.get(f"/v1/specs/{jid}").status_code == 200
    review = _review(jid, MASKED_SSN={"decision": "approve"},
                     CUSTOMER_CATEGORY={"decision": "reject", "comment": "not needed"},
                     RISK_CATEGORY={"decision": "edit", "expression": "'LOW'"})
    assert "INSERT INTO DW.DIM_CUSTOMER" in review["sql"]
    assert "'LOW' AS RISK_CATEGORY" in review["sql"]
    assert "AS CUSTOMER_CATEGORY" not in review["sql"]
    assert review["problems"] == []
    val = client.post(f"/v1/specs/{jid}/validation-runs").json()
    assert val["simulated"]
    run = client.post("/v1/deployments", json={"job_id": jid, "env": "DEV"}).json()
    assert run["passed"] and run["simulated"] and run["rows_written"] == 0
    assert client.post("/v1/deployments", json={"job_id": jid, "env": "PROD"}).status_code == 400


def test_undone_decisions_do_not_linger():
    jid = _start_job()
    assert "AS FIRST_NAME" not in _review(jid, FIRST_NAME={"decision": "reject"})["sql"]
    assert "AS FIRST_NAME" in _review(jid)["sql"]


def test_bad_expression_is_reported():
    review = _review(_start_job(), RISK_CATEGORY={"decision": "edit", "expression": "CASE WHEN ("})
    assert review["problems"]


def test_missing_required_column_fails_validation():
    val = client.post(f"/v1/specs/{_start_job()}/validation-runs").json()
    assert not val["passed"]
    assert "RISK_CATEGORY" in val["checks"][0]["detail"]


def test_unusable_files_are_refused():
    r = _post(target_schema=b"CREATE TABLE ...", source_schema=b"x")
    assert r.status_code == 400 and "CREATE TABLE" in r.json()["detail"]
    r = client.post("/v1/mapping-jobs", files={"target_schema": ("t.sql", b"CREATE TABLE a (x INT)")},
                    data={"source_connection": "db", "source_table": "t"})
    assert r.status_code == 400 and "not set up" in r.json()["detail"]


def test_library_dedupes_and_feeds_the_next_job():
    entry = {"source_column": "CUST_ID", "target_column": "CUSTOMER_ID", "rule": "src.CUST_ID", "project": "Earlier"}
    assert client.post("/v1/library", json={"entries": [entry]}).json()["added"] == 1
    assert client.post("/v1/library", json={"entries": [entry]}).json()["added"] == 0
    spec = client.get(f"/v1/specs/{_start_job()}").json()
    m = next(m for m in spec["mappings"] if m["target_column"] == "CUSTOMER_ID")
    assert m["evidence"] == ["Earlier: CUST_ID -> CUSTOMER_ID (src.CUST_ID)"]
