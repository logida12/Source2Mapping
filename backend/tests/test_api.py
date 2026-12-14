from pathlib import Path

from tests.conftest import signed_in

client = signed_in()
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
    assert val["passed"] and val["load"]["tested"] and val["load"]["rows_loaded"] == 300
    run = client.post("/v1/deployments", json={"job_id": jid, "env": "DEV"}).json()
    assert run["passed"] and run["simulated"] and run["rows_written"] == 0
    assert run["approved_by"] == "Ana Admin"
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
    assert r.status_code == 400 and "no such connection" in r.json()["detail"]


def test_library_dedupes_and_feeds_the_next_job():
    entry = {"source_column": "CUST_ID", "target_column": "CUSTOMER_ID", "rule": "src.CUST_ID", "project": "Earlier"}
    assert client.post("/v1/library", json={"entries": [entry]}).json()["added"] == 1
    assert client.post("/v1/library", json={"entries": [entry]}).json()["added"] == 0
    spec = client.get(f"/v1/specs/{_start_job()}").json()
    m = next(m for m in spec["mappings"] if m["target_column"] == "CUSTOMER_ID")
    assert m["evidence"] == ["Earlier: CUST_ID -> CUSTOMER_ID (src.CUST_ID)"]


def _restart() -> None:
    """Forget everything but the database file, as a restart does."""
    from app.storage import store as module
    module.store.__init__(module.store.path)


def test_work_in_progress_survives_a_restart():
    jid = _start_job()
    mappings = client.get(f"/v1/specs/{jid}").json()["mappings"]
    for m in mappings:
        if m["status"] in {"review", "gap"}:
            m.update(status="approved", reviewer_decision="edit", expression="'X'", source_columns=["BRANCH_CD"])
    assert client.put(f"/v1/specs/{jid}/review", json={"mappings": mappings}).json()["revision"] == 1
    mappings = client.get(f"/v1/mapping-jobs/{jid}").json()["review"]   # now signed
    _restart()
    job = client.get(f"/v1/mapping-jobs/{jid}").json()
    assert job["review"] == mappings
    assert job["draft"]["mappings"] != mappings and job["sql"] is None
    listed = next(j for j in client.get("/v1/mapping-jobs").json() if j["job_id"] == jid)
    assert (listed["total"], listed["to_review"]) == (11, 0)

    _review(jid, RISK_CATEGORY={"decision": "edit", "expression": "'LOW'"})
    client.post(f"/v1/specs/{jid}/validation-runs")
    client.post("/v1/deployments", json={"job_id": jid, "env": "DEV"})
    client.post("/v1/deployments", json={"job_id": jid, "env": "TEST"})
    _restart()
    job = client.get(f"/v1/mapping-jobs/{jid}").json()
    assert "INSERT INTO" in job["sql"] and job["checks"] and [r["env"] for r in job["runs"]] == ["TEST", "DEV"]
    assert job["review"] == mappings   # generating SQL keeps the reviewer's own view

    client.put(f"/v1/specs/{jid}/review", json={"mappings": mappings})
    job = client.get(f"/v1/mapping-jobs/{jid}").json()
    assert job["sql"] is None and job["checks"] is None   # out of date after a change


def test_job_list_shows_progress():
    def listed() -> tuple:
        j = next(j for j in client.get("/v1/mapping-jobs").json() if j["job_id"] == jid)
        return j["generated"], j["checked"], j["deployed"], j["simulated"]

    jid = _start_job()
    assert listed() == (False, False, [], False)
    _review(jid, RISK_CATEGORY={"decision": "edit", "expression": "'LOW'"})
    assert listed() == (True, False, [], False)
    client.post(f"/v1/specs/{jid}/validation-runs")
    assert client.post("/v1/deployments", json={"job_id": jid, "env": "TEST"}).status_code == 400   # DEV first
    for env in ("DEV", "TEST", "DEV"):
        client.post("/v1/deployments", json={"job_id": jid, "env": env})
    assert listed() == (True, True, ["DEV", "TEST"], True)


def test_review_must_match_the_job():
    jid = _start_job()
    assert client.put(f"/v1/specs/{jid}/review", json={"mappings": []}).status_code == 400


def test_delete_job():
    jid = _start_job()
    assert client.post("/v1/deployments", json={"job_id": jid, "env": "DEV"}).status_code == 400   # nothing checked
    assert client.delete(f"/v1/mapping-jobs/{jid}").status_code == 204
    assert client.get(f"/v1/mapping-jobs/{jid}").status_code == 404
    assert client.delete(f"/v1/mapping-jobs/{jid}").status_code == 404


def test_uploaded_rows_are_not_stored():
    from app.storage.store import store
    _start_job()
    data = store.path.read_bytes()
    for value in (b"912633920", b"wei.garcia0@example.com", b"19930128"):   # first row of the sample
        assert value not in data
