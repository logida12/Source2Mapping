"""The test load runs the generated SQL on the sample rows."""
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services import samples

client = TestClient(app)
SOURCE = b"""CREATE TABLE S.PEOPLE (
  PERSON_ID VARCHAR(10) COMMENT 'Person id', START_DT VARCHAR(10) COMMENT 'Start date',
  AMOUNT VARCHAR(12) COMMENT 'Amount', GRADE CHAR(2) COMMENT 'Grade code', EMAIL VARCHAR(80) COMMENT 'Email address')"""
TARGET = b"""CREATE TABLE D.PERSON (
  PERSON_KEY BIGINT GENERATED ALWAYS AS IDENTITY, PERSON_ID VARCHAR(4) NOT NULL COMMENT 'Person id',
  START_DATE DATE COMMENT 'Start date', AMOUNT DECIMAL(6, 2) COMMENT 'Amount',
  GRADE_NAME VARCHAR(20) COMMENT 'Grade name', EMAIL VARCHAR(80) COMMENT 'Masked email address')"""
HEAD = "PERSON_ID,START_DT,AMOUNT,GRADE,EMAIL\n"
CLEAN = HEAD + "P1,20240131,10.50,A,ann@example.com\nP2,20240229,20,B,bob@example.com\nP3,20240301,7.25,A,cy@example.com\n"
GRADES = b"CODE,GRADE_NAME\nA,Senior\nB,Junior\n"


def start(rows: str = CLEAN, lookup: bytes | None = GRADES, **rules: str) -> dict:
    """Run a job, accept everything, replace some rules, and validate."""
    files = {"source_schema": ("s.sql", SOURCE), "target_schema": ("t.sql", TARGET),
             "source_sample": ("rows.csv", rows.encode())}
    if lookup:
        files["reference"] = ("grades.csv", lookup)
    r = client.post("/v1/mapping-jobs", files=files, data={"reference_name": "REF.GRADE"} if lookup else {})
    assert r.status_code == 200, r.text
    job = r.json()
    decisions = {m["target_column"]: {"decision": "approve"} for m in job["spec"]["mappings"] if m["expression"]}
    decisions |= {c: {"decision": "edit", "expression": e} for c, e in rules.items()}
    sql = client.post(f"/v1/specs/{job['job_id']}/reviews", json={"decisions": decisions}).json()
    assert sql["problems"] == []
    return {"id": job["job_id"], **validate(job["job_id"])}


def validate(jid: str) -> dict:
    return client.post(f"/v1/specs/{jid}/validation-runs").json()


def check(run: dict, name: str) -> dict:
    return next(c for c in run["checks"] if c["name"] == name)


def test_clean_rows_all_load():
    run = start()
    assert run["passed"] and run["load"]["tested"]
    assert (run["load"]["rows_read"], run["load"]["rows_loaded"], run["load"]["rows_written"]) == (3, 3, 3)
    first = run["preview"]["rows"][0]
    assert (first["PERSON_ID"], first["START_DATE"], first["AMOUNT"], first["GRADE_NAME"]) == \
        ("P1", "2024-01-31", "10.50", "Senior")
    assert first["EMAIL"] == "a***@example.com"


def test_each_bad_row_is_found_and_explained():
    run = start(CLEAN + "P4,20241399,1,A,d@example.com\nP5,20240101,99999,A,e@example.com\n"
                ",20240101,1,A,f@example.com\nTOOLONG,20240101,1,A,g@example.com\n")
    assert not run["passed"]
    assert (run["load"]["rows_read"], run["load"]["rows_loaded"], run["load"]["rows_rejected"]) == (7, 3, 4)
    assert "'20241399' (row 4)" in check(run, "START_DATE: conversion")["detail"]
    assert "'99999' (row 5)" in check(run, "AMOUNT: conversion")["detail"]
    assert "(row 6)" in check(run, "PERSON_ID: required")["detail"]
    assert "'TOOLONG' (row 7)" in check(run, "PERSON_ID: too long")["detail"]
    assert check(run, "Test load")["res"] == "Fail"


def test_try_functions_load_bad_values_as_empty():
    run = start(CLEAN + "P4,20241399,x,A,d@example.com\n", START_DATE="TRY_TO_DATE(src.START_DT, 'yyyyMMdd')",
                AMOUNT="TRY_CAST(src.AMOUNT AS DECIMAL(6, 2))")
    assert run["passed"] and run["load"]["rows_loaded"] == 4
    emptied = check(run, "Values that became empty")
    assert emptied["res"] == "Info" and "START_DATE (1 row)" in emptied["detail"] and "AMOUNT (1 row)" in emptied["detail"]


def test_repeated_lookup_codes_repeat_rows():
    run = start(lookup=GRADES + b"A,Principal\n")
    assert not run["passed"] and run["load"]["rows_written"] == 5
    assert "3 rows became 5" in check(run, "Row count")["detail"]


def test_personal_values_stay_out_of_the_checks():
    # The reviewer points a number at a sensitive column, so every value fails.
    run = start(AMOUNT="CAST(src.EMAIL AS DECIMAL(6, 2))")
    detail = check(run, "AMOUNT: conversion")["detail"]
    assert "3 values" in detail and "@" not in detail
    saved = client.get(f"/v1/mapping-jobs/{run['id']}").json()
    assert saved["load"]["rows_rejected"] == 3 and "preview" not in saved["load"]


@pytest.mark.parametrize(("rule", "res", "says"), [
    ("src.NOPE", "Fail", "uses NOPE, which is not in S.PEOPLE"),
    ("NOPE", "Fail", "uses NOPE"),
    ("my_udf(src.GRADE)", "Skipped", "function or table"),
    ("(SELECT max(content) FROM read_text('/etc/passwd'))", "Skipped", "function or table"),
    ("CASE WHEN src.AMOUNT > 5 THEN 'A' END", "Skipped", "Add a CAST"),
])
def test_sql_that_cannot_run(rule: str, res: str, says: str):
    run = start(GRADE_NAME=rule)
    assert not run["load"]["tested"] and not run["load"]["needs"]
    assert check(run, "Test load")["res"] == res and says in check(run, "Test load")["detail"]


def test_text_without_a_cast_is_flagged():
    assert "AMOUNT" in check(start(AMOUNT="src.AMOUNT"), "Explicit types")["detail"]


def test_slow_sql_is_stopped(monkeypatch):
    monkeypatch.setattr("app.services.testload.SECONDS", .5)
    run = start(GRADE_NAME="(SELECT CAST(count(*) AS STRING) FROM range(100000000000) a, range(1000) b)")
    assert "was stopped" in run["load"]["reason"]


def test_rows_can_be_added_again_after_a_restart():
    run = start()
    samples._held.clear()
    again = validate(run["id"])
    assert again["load"]["needs"] == ["source_sample", "reference"] and check(again, "Test load")["res"] == "Skipped"
    url = f"/v1/mapping-jobs/{run['id']}/samples"
    assert client.post(url, files={"source_sample": ("x.csv", b"OTHER\n1\n")}).status_code == 400
    assert client.post(url).status_code == 400
    assert client.post(url, files={"source_sample": ("rows.csv", CLEAN.encode())}).status_code == 204
    assert validate(run["id"])["load"]["needs"] == ["reference"]
    assert client.post(url, files={"reference": ("grades.csv", GRADES)}).status_code == 204
    assert validate(run["id"])["load"]["rows_loaded"] == 3


def test_changing_a_decision_clears_the_result():
    run = start()
    job = client.get(f"/v1/mapping-jobs/{run['id']}").json()
    assert job["load"]["tested"]
    client.put(f"/v1/specs/{run['id']}/review", json={"mappings": job["spec"]["mappings"]})
    assert client.get(f"/v1/mapping-jobs/{run['id']}").json()["load"] is None
