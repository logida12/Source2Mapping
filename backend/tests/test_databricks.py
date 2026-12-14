"""The Databricks connection: signing in, starting a job from tables, and loading. Uses a stand-in server."""
import itertools

import httpx
import pytest
import sqlglot
from pydantic import SecretStr
from sqlglot import exp

from app import check_databricks
from app.config import settings
from app.services import databricks, deploy, samples, source
from app.services.databricks import DatabaseError, Databricks, literal_free
from app.storage.store import store
from tests.conftest import signed_in
from tests.fake_databricks import SAMPLES, TOKEN, Warehouse, retail

client = signed_in()
SOURCES = ["raw.sales.orders", "raw.crm.customers", "raw.crm.customer_address", "raw.ref.stores"]
TARGET = "dev.dw.fact_order"


@pytest.fixture
def warehouse(monkeypatch) -> Warehouse:
    w = retail()
    for k, v in {"host": "https://fake.cloud.databricks.com/?o=1", "warehouse_id": "/sql/1.0/warehouses/wh1",
                 "token": SecretStr(TOKEN), "source_catalogs": "raw", "dev_catalog": "dev",
                 "test_catalog": "test"}.items():
        monkeypatch.setattr(settings, f"databricks_{k}", v)
    monkeypatch.setattr(Databricks, "transport", w.transport())
    monkeypatch.setattr(Databricks, "poll", 0.001)
    databricks._tokens.clear()
    return w


def start(status: int = 200, **data):
    data = {"source_connection": "Databricks", "source_tables": SOURCES, "target_table": "dw.fact_order", **data}
    r = client.post("/v1/mapping-jobs", data={k: v for k, v in data.items() if v is not None})
    assert r.status_code == status, r.text
    return r.json() if status == 200 else r.json()["detail"]


def ready(job: dict | None = None, **rules: str) -> dict:
    """A job whose joins and mappings are approved, with its checks run."""
    job = job or start()
    latest = {"customer_address": {"latest_by": "customer_address.updated_dt"}}
    joins = [{**j, "status": "approved", **latest.get(j["alias"], {})} for j in job["spec"]["joins"]]
    url = f"/v1/specs/{job['job_id']}"
    r = client.put(f"{url}/review", json={"mappings": job["spec"]["mappings"], "joins": joins})
    assert r.status_code == 200, r.text
    decisions = {m["target_column"]: {"decision": "approve"} for m in job["spec"]["mappings"] if m["expression"]}
    decisions |= {c: {"decision": "edit", "expression": e} for c, e in rules.items()}
    r = client.post(f"{url}/reviews", json={"decisions": decisions})
    assert r.status_code == 200, r.text
    job["checks"] = client.post(f"{url}/validation-runs").json()
    return job


def send(job: dict, env: str = "DEV", mode: str | None = None, status: int = 200):
    r = client.post("/v1/deployments", json={"job_id": job["job_id"], "env": env, "mode": mode})
    assert r.status_code == status, r.text
    return r.json() if status == 200 else r.json()["detail"]


def failed(run: dict) -> str:
    assert not run["passed"], run
    return next(c["detail"] for c in run["checks"] if c["res"] == "Fail")


# ----- Connecting -----
def test_nothing_is_set_up_by_default():
    assert client.get("/v1/connections").json() == {"connections": [], "problem": "", "targets": False}
    assert [(e["configured"], e["live"]) for e in client.get("/v1/environments").json()["environments"]] \
        == [(True, False), (True, False), (False, False)]
    assert start(400) == "No Databricks connection is set up."


def test_connection_is_listed_without_secrets(warehouse):
    r = client.get("/v1/connections")
    assert r.json() == {"connections": ["Databricks"], "problem": "", "targets": True} and TOKEN not in r.text
    url = "/v1/connections/Databricks/tables"
    assert {*SOURCES, TARGET} == {t["name"] for t in client.get(url).json()["tables"]}
    assert [t["name"] for t in client.get(f"{url}?side=target").json()["tables"]] == ["dw.fact_order"]
    assert client.get("/v1/connections/Other/tables").status_code == 404


@pytest.mark.parametrize(("change", "message"), [
    ({"host": "http://example.com"}, "must look like"), ({"host": None}, "HOST is missing"),
    ({"warehouse_id": None}, "WAREHOUSE_ID is missing"), ({"token": None}, "TOKEN"),
    ({"test_catalog": "DEV"}, "must differ"),
])
def test_half_finished_settings_are_explained(warehouse, monkeypatch, change, message):
    for k, v in change.items():
        monkeypatch.setattr(settings, f"databricks_{k}", v)
    r = client.get("/v1/connections").json()
    assert r["connections"] == [] and message in r["problem"]


def test_service_principal_sign_in(warehouse, monkeypatch):
    monkeypatch.setattr(settings, "databricks_token", None)
    monkeypatch.setattr(settings, "databricks_client_id", "robot")
    monkeypatch.setattr(settings, "databricks_client_secret", SecretStr("robot-secret"))
    with Databricks() as db:
        assert db.run("SELECT 1 AS a").rows == [["1"]]
    databricks._tokens.clear()
    monkeypatch.setattr(settings, "databricks_client_secret", SecretStr("wrong"))
    with Databricks() as db, pytest.raises(DatabaseError, match="client ID and secret"):
        db.run("SELECT 1")


def test_errors_are_readable_and_hide_the_token(warehouse, monkeypatch):
    with Databricks() as db, pytest.raises(DatabaseError) as e:
        db.run("SELECT * FROM nowhere")
    assert TOKEN not in str(e.value)
    monkeypatch.setattr(settings, "databricks_token", SecretStr("expired"))
    assert "refused the sign-in" in start(400)
    monkeypatch.setattr(settings, "databricks_token", SecretStr(TOKEN))
    monkeypatch.setattr(settings, "databricks_warehouse_id", "other")
    assert "does not know this warehouse" in start(400)


def test_messages_do_not_quote_data():
    text = ("[CAST_INVALID_INPUT] The value '123-45-6789' of the type \"STRING\" cannot be cast to \"DATE\". "
            "SQLSTATE: 22018\nmore")
    assert literal_free(text) == '[CAST_INVALID_INPUT] The value of the type "STRING" cannot be cast to "DATE".'


def test_long_answers_come_in_parts_and_slow_ones_are_waited_for(warehouse):
    warehouse.chunk, warehouse.polls = 7, 3
    with Databricks() as db:
        assert len(db.run("SELECT * FROM raw.sales.orders").rows) == 300
        short = db.run("SELECT * FROM raw.sales.orders", row_limit=10)
    assert len(short.rows) == 10 and short.truncated


def test_connection_check_command(warehouse, monkeypatch, capsys):
    assert check_databricks.main(["--write", "dw"]) == 0
    assert "dev.dw: tables can be created, loaded and dropped." in capsys.readouterr().out and warehouse.left_over() == []
    warehouse.fail["INSERT"] = "no permission"
    assert check_databricks.main(["--write", "dw"]) == 1 and warehouse.left_over() == []
    monkeypatch.setattr(settings, "databricks_host", None)
    monkeypatch.setattr(settings, "databricks_token", None)
    monkeypatch.setattr(settings, "databricks_warehouse_id", None)
    assert check_databricks.main([]) == 1 and "Not set up" in capsys.readouterr().out


def test_a_statement_that_takes_too_long_is_stopped(warehouse):
    warehouse.polls = 10_000
    with Databricks() as db, pytest.raises(DatabaseError, match="was stopped"):
        db.run("SELECT 1", minutes=0)


# ----- Starting a job -----
def test_definition_as_databricks_writes_it(warehouse):
    warehouse.create("raw.crm.orders2", """CREATE TABLE raw.crm.orders2 (
  id BIGINT GENERATED BY DEFAULT AS IDENTITY (START WITH 1 INCREMENT BY 1),
  customer_id STRING COLLATE UTF8_BINARY NOT NULL COMMENT 'Who\\'s order',
  state STRING DEFAULT 'new' NOT NULL,
  made_on DATE GENERATED ALWAYS AS (CAST(made_at AS DATE)),
  made_at TIMESTAMP MASK raw.crm.hide USING COLUMNS (state),
  tags ARRAY<STRING>,
  ship STRUCT<city: STRING, zip: STRING>,
  CONSTRAINT `orders2_pk` PRIMARY KEY (`id`) RELY,
  CONSTRAINT `orders2_fk` FOREIGN KEY (`customer_id`) REFERENCES `raw`.`crm`.`customers` (`CUST_ID`))
USING delta
CLUSTER BY (made_on)
COMMENT 'Orders'
DEFAULT COLLATION UTF8_BINARY
TBLPROPERTIES (
  'delta.enableDeletionVectors' = 'true',
  'delta.feature.allowColumnDefaults' = 'supported')
WITH ROW FILTER raw.crm.mine ON (state)
""")
    with Databricks() as db:
        d = source.describe(db, "raw.crm.orders2")
    assert d.exact and d.table.primary == ["id"] and d.table.foreign == [(["customer_id"], "raw.crm.customers", ["CUST_ID"])]
    assert [c.name for c in d.table.columns if c.identity] == ["id"] and {"STATE", "MADE_ON"} <= d.defaults


def test_job_from_database_tables(warehouse):
    spec = start()["spec"]
    assert (spec["source_table"], spec["target_table"], spec["rows_profiled"]) == ("raw.sales.orders", "dw.fact_order", 300)
    m = {x["target_column"]: x for x in spec["mappings"]}
    assert m["order_key"]["rule_type"] == "generated"   # only the definition says that it is an identity column
    assert m["customer_name"]["source_columns"] == ["customers.fname", "customers.lname"]
    assert {j["alias"]: j["match_pct"] for j in spec["joins"]} == {"customers": 98, "stores": 100, "customer_address": 98}


def test_one_table_and_an_uploaded_target(warehouse):
    target = ("t.sql", (SAMPLES / "target_schema.sql").read_bytes())
    r = client.post("/v1/mapping-jobs", files={"target_schema": target},
                    data={"source_connection": "Databricks", "source_table": "raw.sales.orders"})
    assert r.status_code == 200, r.text
    assert r.json()["spec"]["source_table"] == "raw.sales.orders" and not r.json()["spec"]["joins"]


@pytest.mark.parametrize(("data", "message"), [
    ({"source_tables": ["dw.orders"]}, "catalog.schema.table"),
    ({"source_tables": ["hr.pay.salaries"]}, "may not read the catalog hr"),
    ({"source_tables": ["raw.crm.x; DROP TABLE y"]}, "catalog.schema.table"),
    ({"source_tables": ["raw.crm.nope"]}, "does not exist"),
    ({"target_table": "other.dw.fact_order"}, "schema.table"),
    ({"target_table": None}, "Add a target schema"),
    ({"source_tables": None}, "Choose a source table"),
    ({"source_connection": "Other"}, "no such connection"),
])
def test_tables_that_cannot_be_used(warehouse, data, message):
    assert message in start(400, **data)


def test_large_joined_tables_are_read_by_key(warehouse, monkeypatch):
    """Any 60 customers would match few orders. The app reads the customers of the sampled orders instead."""
    monkeypatch.setattr("app.agent.pipeline.JOINED_ROWS", 60)
    monkeypatch.setattr(settings, "profile_rows", 30)
    joins = {j["alias"]: j for j in start(source_table="raw.sales.orders")["spec"]["joins"]}
    assert joins["customers"]["match_pct"] > 90 and joins["customer_address"]["max_rows"] == 2


def test_rows_are_read_again_after_a_restart(warehouse):
    job = start()
    samples._held.clear()
    ready(job)
    assert job["checks"]["passed"] and job["checks"]["load"]["rows_loaded"] == 300


# ----- Loading -----
def test_dev_then_test(warehouse):
    job = ready()
    assert "Deploy to DEV first" in send(job, "TEST", status=400)
    run = send(job)
    assert run["passed"] and not run["simulated"], run["checks"]
    assert run["rows_written"] == 300 and run["target_table"] == TARGET
    assert warehouse.count(TARGET) == 300 and warehouse.count("test.dw.fact_order") == 0 and warehouse.left_over() == []
    row = warehouse.db.execute(
        f"SELECT order_key, order_date, order_amount, store_name FROM {TARGET} ORDER BY order_number").fetchone()
    assert all(v is not None for v in row)
    assert any("TO VERSION AS OF 0" in c["detail"] for c in run["checks"])
    assert send(job, "TEST")["passed"] and warehouse.count("test.dw.fact_order") == 300
    event = client.get("/v1/history", params={"job_id": job["job_id"]}).json()[0]
    assert (event["action"], event["detail"]) == ("job.deployed", "300 rows added to test.dw.fact_order")


def test_rows_already_there_need_a_choice(warehouse):
    job = ready()
    send(job)
    before = len(warehouse.statements)
    assert send(job) == {"existing_rows": 300, "target_table": TARGET}
    assert not any(s.startswith(("CREATE", "INSERT")) for s in warehouse.statements[before:])
    assert send(job, mode="append")["rows_written"] == 300 and warehouse.count(TARGET) == 600
    assert send(job, mode="replace")["passed"] and warehouse.count(TARGET) == 300


def test_changed_sql_goes_to_dev_again(warehouse):
    job = ready()
    send(job)
    ready(job, order_status="'X'")
    assert "SQL changed" in send(job, "TEST", status=400)


@pytest.mark.parametrize(("fill", "message"), [
    ("UPDATE raw.sales.orders SET AMT = '99999999999'", ""),
    ("UPDATE raw.sales.orders SET STATUS = 'much too long here'", "order_status is too long for VARCHAR(10) in 300 rows"),
    ("INSERT INTO raw.crm.customers SELECT * FROM raw.crm.customers", "a join repeats rows"),
    ("DELETE FROM raw.sales.orders", "no rows"),
])
def test_failed_checks_leave_the_target_alone(warehouse, fill, message):
    job = ready()
    warehouse.db.execute(fill)
    run = send(job)
    assert message in failed(run) and "Nothing was loaded" in failed(run) and run["rows_written"] == 0
    assert warehouse.count(TARGET) == 0 and warehouse.left_over() == []
    assert send(job, "TEST", status=400) == "Deploy to DEV first."
    event = client.get("/v1/history", params={"job_id": job["job_id"]}).json()[0]
    assert event["action"] == "job.deploy_failed"


def test_primary_key_is_checked(warehouse):
    ddl = warehouse.tables[TARGET][1].replace("COMMENT 'Load time'", "COMMENT 'Load time', PRIMARY KEY (ORDER_NUMBER)")
    warehouse.create(TARGET, ddl)
    job = ready()
    assert send(job)["passed"]
    assert "300 rows are already in" in failed(send(job, mode="append"))
    assert send(job, mode="replace")["passed"] and warehouse.count(TARGET) == 300


def test_target_that_changed_since_the_mapping(warehouse):
    job = ready()
    ddl = warehouse.tables[TARGET][1]
    for new, form, message in [(ddl.replace("STORE_REGION", "REGION"), "DELTA", "no column store_region"),
                               (ddl.replace("LOAD_TS", "BATCH_ID INT NOT NULL, LOAD_TS"), "DELTA", "a rule: batch_id"),
                               (ddl, "PARQUET", "not a Delta table")]:
        warehouse.create(TARGET, new, form=form)
        assert message in failed(send(job))
    del warehouse.tables[TARGET]
    assert "does not exist" in failed(send(job))


def test_insert_that_fails_loads_nothing(warehouse):
    job = ready()
    warehouse.fail["INSERT INTO"] = "[DELTA_VIOLATE] The value 'secret' of the type X cannot be stored.\nrow: secret"
    text = failed(send(job))
    assert "Nothing was loaded" in text and "secret" not in text and warehouse.left_over() == []


def test_contact_lost_during_the_insert_is_not_called_nothing_loaded(warehouse):
    job = ready()

    def drop(method: str, path: str, sql: str) -> None:
        if sql.startswith("INSERT"):
            raise httpx.ReadTimeout("gone")
    warehouse.hook = drop
    text = failed(send(job))
    assert "may or may not have finished" in text and "Nothing was loaded" not in text


def test_contact_lost_while_waiting_is_picked_up_again(warehouse):
    job, tries = ready(), []
    warehouse.polls = 2

    def flaky(method: str, path: str, sql: str) -> None:
        tries.append(1)
        if method == "GET" and len(tries) % 3 == 0:
            raise httpx.ReadError("gone")
    warehouse.hook = flaky
    assert send(job)["passed"] and warehouse.count(TARGET) == 300


def test_load_that_takes_too_long_is_stopped(warehouse, monkeypatch):
    job, clock = ready(), itertools.count(0, 900)

    def slow(method: str, path: str, sql: str) -> None:
        if sql.startswith("INSERT"):
            warehouse.polls = 10_000
            monkeypatch.setattr("app.services.databricks.time.monotonic", lambda: next(clock))
        elif sql:
            warehouse.polls = 0
    warehouse.hook = slow
    assert "was stopped. Nothing was loaded" in failed(send(job)) and warehouse.count(TARGET) == 0


def test_staging_table_that_cannot_be_removed_is_named(warehouse):
    job = ready()
    warehouse.fail["DROP TABLE"] = "no permission"
    run = send(job)
    assert run["passed"]
    assert any(c["name"] == "Clean up" and "dev.dw._rainai_run_" in c["detail"] for c in run["checks"])


def test_one_load_per_table_at_a_time(warehouse):
    job = ready()
    deploy._busy.add(TARGET)
    try:
        assert "being loaded right now" in send(job, status=400)
    finally:
        deploy._busy.clear()


@pytest.mark.parametrize(("rule", "message"), [
    ("(SELECT max(pay) FROM hr.salaries)", "reads HR.SALARIES"),
    ("secret('scope', 'key')", "secret is not allowed"),
    ("ai_query('m', src.status)", "ai_query is not allowed"),
    ("(SELECT 1 FROM read_files('/Volumes/x'))", "not a table of this job"),
    ("java_method('java.lang.System', 'getenv')", "not allowed"),
])
def test_rules_cannot_reach_outside_the_job(warehouse, rule, message):
    job = ready(order_status=rule)
    before = len(warehouse.statements)
    assert send(job, status=400)
    assert len(warehouse.statements) == before
    with pytest.raises(ValueError, match=message):
        deploy._select(store.get_job(job["job_id"]))


def test_only_configured_environments_are_live(warehouse, monkeypatch):
    monkeypatch.setattr(settings, "databricks_test_catalog", None)
    envs = client.get("/v1/environments").json()["environments"]
    assert [(e["configured"], e["live"], e["catalog"]) for e in envs] \
        == [(True, True, "dev"), (False, False, ""), (False, False, "")]


def test_simulated_dev_run_does_not_open_a_real_test(warehouse, monkeypatch):
    job = ready()
    with monkeypatch.context() as m:
        m.setattr(settings, "databricks_dev_catalog", None)
        m.setattr(settings, "databricks_test_catalog", None)
        assert send(job)["simulated"]
    assert "Deploy to DEV first" in send(job, "TEST", status=400) and warehouse.count("test.dw.fact_order") == 0


# ----- The sample script people run in a new workspace -----
def test_setup_script_gives_a_job_that_loads(warehouse, monkeypatch):
    script = (SAMPLES / "databricks_setup.sql").read_text(encoding="utf-8")
    statements = [s for s in sqlglot.parse(script, read="databricks") if s]
    assert not [s for s in statements if isinstance(s, exp.Command)]   # every statement is understood
    creates = {f"workspace.{s.this.this.sql()}": s for s in statements if isinstance(s, exp.Create) and s.kind == "TABLE"}
    inserts = {f"workspace.{s.this.this.sql()}": s.expression for s in statements if isinstance(s, exp.Insert)}
    for full, create in creates.items():
        rows = [[None if isinstance(v, exp.Null) else (v.this.name if isinstance(v, exp.Cast) else v.name)
                 for v in row.expressions] for row in inserts[full].expressions] if full in inserts else None
        warehouse.create(full, create.sql("databricks"), rows)
    for name in ("crm.customers", "crm.customer_address", "sales.orders", "ref.stores"):
        ours, theirs = (warehouse.db.execute(f"SELECT * FROM {t} ORDER BY ALL").fetchall()
                        for t in (f"workspace.rainai_{name}", f"raw.{name}"))
        assert ours == theirs and ours
    monkeypatch.setattr(settings, "databricks_source_catalogs", "workspace")
    monkeypatch.setattr(settings, "databricks_dev_catalog", "workspace")
    job = ready(start(source_tables=[f"workspace.rainai_{s[4:]}" for s in SOURCES], target_table="rainai_dw.fact_order"))
    run = send(job)
    assert run["passed"] and run["rows_written"] == 300 and warehouse.count("workspace.rainai_dw.fact_order") == 300
