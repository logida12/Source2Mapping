"""Several source tables: finding the joins, reviewing them, and loading through them."""
import pytest

from app.agent.inputs import File, InputError
from app.agent.joins import join_sql, short
from app.agent.pipeline import JobFiles, run
from app.agent.sqlgen import sql_problems
from app.models.spec import JoinKey, Spec, TableJoin
from app.services import samples
from tests.conftest import signed_in
from tests.test_agent import SAMPLES, by_target, sources, sql

client = signed_in()
FOLDER = SAMPLES / "retail_orders"
ROWS = ["orders.csv", "customers.csv", "customer_address.csv", "stores.csv"]
LATEST = "customer_address.UPDATED_DT"


def retail(name: str) -> File:
    return File(name, (FOLDER / name).read_bytes())


def rows(name: str, text: str) -> File:
    return File(name, text.encode())


def keys(spec: Spec) -> dict:
    return {j.alias: [(k.left, k.right) for k in j.keys] for j in spec.joins}


# ----- Finding the joins -----
def test_retail_sample():
    spec = run(JobFiles(retail("target_schema.sql"), [retail("source_schema.sql")], [retail(r) for r in ROWS]))
    assert spec.source_table == "SALES.ORDERS" and spec.rows_profiled == 300
    assert keys(spec) == {"customers": [("CUST_ID", "customers.CUST_ID")], "stores": [("STORE_CD", "stores.STORE_CD")],
                          "customer_address": [("CUST_ID", "customer_address.CUST_ID")]}
    j = {x.alias: x for x in spec.joins}
    assert (j["customers"].status, j["customers"].match_pct, j["customers"].max_rows) == ("recommended", 98.0, 1)
    assert j["customer_address"].status == "review" and "up to 2 rows per key" in j["customer_address"].warnings[0]
    assert sources(spec) == {
        "ORDER_KEY": [], "ORDER_NUMBER": ["ORDER_ID"], "ORDER_DATE": ["ORDER_DT"], "ORDER_AMOUNT": ["AMT"],
        "ORDER_STATUS": ["STATUS"], "CUSTOMER_ID": ["CUST_ID"], "CUSTOMER_NAME": ["customers.FNAME", "customers.LNAME"],
        "CUSTOMER_SEGMENT": ["customers.SEGMENT"], "CUSTOMER_CITY": ["customer_address.CITY"],
        "STORE_NAME": ["stores.STORE_NM"], "STORE_REGION": ["stores.REGION"], "LOAD_TS": []}
    assert "customers.CUST_ID" not in spec.unused_source_columns and "customers.EMAIL" in spec.unused_source_columns


def test_main_table_can_be_chosen():
    files = JobFiles(retail("target_schema.sql"), retail("source_schema.sql"), source_table="crm.customers")
    assert run(files).source_table == "CRM.CUSTOMERS"
    files.source_table = "NOPE"
    with pytest.raises(InputError, match="no source table called NOPE. Tables: CRM.CUSTOMERS"):
        run(files)


TARGET = "CREATE TABLE D.FACT_ORDER_LINE (LINE_NUMBER INT, QUANTITY INT, ORDER_DATE DATE, CUSTOMER_NAME VARCHAR(50), PRODUCT_NAME VARCHAR(50))"


def test_declared_keys_and_a_chain_of_tables_without_rows():
    spec = run(JobFiles(sql(TARGET), sql("""
        CREATE TABLE S.CUSTOMER (ID INT PRIMARY KEY, NAME VARCHAR(50));
        CREATE TABLE S.PRODUCT (ID INT PRIMARY KEY, NAME VARCHAR(50));
        CREATE TABLE S.ORDERS (ID INT PRIMARY KEY, CUSTOMER_ID INT REFERENCES S.CUSTOMER (ID), ORDER_DATE DATE);
        CREATE TABLE S.ORDER_LINES (ORDER_ID INT, LINE_NO INT, PROD INT, QTY INT,
          CONSTRAINT fk1 FOREIGN KEY (ORDER_ID) REFERENCES S.ORDERS (ID), FOREIGN KEY (PROD) REFERENCES S.PRODUCT)""")))
    assert spec.source_table == "S.ORDER_LINES"
    assert keys(spec) == {"orders": [("ORDER_ID", "orders.ID")], "product": [("PROD", "product.ID")],
                          "customer": [("orders.CUSTOMER_ID", "customer.ID")]}
    assert all(j.status == "recommended" and j.declared for j in spec.joins)
    assert sources(spec)["CUSTOMER_NAME"] == ["customer.NAME"] and sources(spec)["PRODUCT_NAME"] == ["product.NAME"]


def test_plain_id_columns_are_not_joined_to_each_other():
    spec = run(JobFiles(sql("CREATE TABLE D.DIM_STAFF (STAFF_ID INT, OFFICE_CITY VARCHAR(20))"),
                        sql("CREATE TABLE STAFF (ID INT, OFFICE_ID INT); CREATE TABLE OFFICE (ID INT, CITY VARCHAR(20))"),
                        [rows("staff.csv", "ID,OFFICE_ID\n1,3\n2,3\n3,1\n"), rows("office.csv", "ID,CITY\n1,Ayr\n2,Bath\n3,Cork\n")]))
    assert keys(spec) == {"office": [("OFFICE_ID", "office.ID")]}


def test_key_of_two_columns():
    spec = run(JobFiles(sql("CREATE TABLE D.SHIPMENT (ORDER_NO INT, LINE_NO INT, CARRIER VARCHAR(9), QTY INT)"),
                        sql("CREATE TABLE SHIPMENT (ORDER_NO INT, LINE_NO INT, CARRIER VARCHAR(9));"
                            "CREATE TABLE LINES (ORDER_NO INT, LINE_NO INT, QTY INT)"),
                        [rows("shipment.csv", "ORDER_NO,LINE_NO,CARRIER\n1,1,A\n1,2,B\n2,1,A\n"),
                         rows("lines.csv", "ORDER_NO,LINE_NO,QTY\n1,1,5\n1,2,6\n2,1,7\n2,2,8\n")]))
    assert set(keys(spec)["lines"]) == {("ORDER_NO", "lines.ORDER_NO"), ("LINE_NO", "lines.LINE_NO")}
    assert spec.joins[0].max_rows == 1


def test_two_possible_keys_need_a_person():
    spec = run(JobFiles(sql("CREATE TABLE D.ORDERS (ORDER_ID INT, CITY VARCHAR(20))"),
                        sql("CREATE TABLE ORDERS (ORDER_ID INT, BILL_ADDRESS_ID INT, SHIP_ADDRESS_ID INT);"
                            "CREATE TABLE ADDRESS (ADDRESS_ID INT PRIMARY KEY, CITY VARCHAR(20))"),
                        [rows("orders.csv", "ORDER_ID,BILL_ADDRESS_ID,SHIP_ADDRESS_ID\n1,10,11\n2,11,12\n"),
                         rows("address.csv", "ADDRESS_ID,CITY\n10,Ayr\n11,Bath\n12,Cork\n")]))
    j = spec.joins[0]
    assert j.status == "review" and any("also fits" in w for w in j.warnings) and len(j.alternatives) == 1


def test_a_column_found_in_two_tables_is_questioned():
    spec = run(JobFiles(sql("CREATE TABLE D.SALE (SALE_ID INT, CURRENCY VARCHAR(3))"),
                        sql("CREATE TABLE SALE (SALE_ID INT, SHOP_ID INT, CURRENCY VARCHAR(3));"
                            "CREATE TABLE SHOP (SHOP_ID INT PRIMARY KEY, CURRENCY VARCHAR(3))")))
    m = by_target(spec)["CURRENCY"]
    assert m.source_columns == ["CURRENCY"] and "shop.CURRENCY matches just as well" in m.warnings[0] and m.status == "review"


@pytest.mark.parametrize(("files", "message"), [
    ([rows("a.csv", "OTHER\n1\n")], "none of the columns in any source table"),
    ([retail("orders.csv"), File("orders2.csv", retail("orders.csv").data)], "both look like rows of SALES.ORDERS"),
])
def test_sample_files_that_do_not_fit(files, message):
    with pytest.raises(InputError, match=message):
        run(JobFiles(retail("target_schema.sql"), retail("source_schema.sql"), files))


def test_table_names():
    assert [short(t) for t in ("CRM.STG_CUSTOMERS", "ADDRESSES", "Countries", "SALES.ORDER_LINES", "BUS", "dim_Address")] \
        == ["CUSTOMER", "ADDRESS", "COUNTRY", "ORDER_LINE", "BUS", "ADDRESS"]


@pytest.mark.parametrize("dialect", ["databricks", "snowflake", "postgres", "bigquery"])
def test_join_sql_in_each_dialect(dialect):
    spec = run(JobFiles(retail("target_schema.sql"), retail("source_schema.sql")))
    spec.dialect = dialect
    j = next(x for x in spec.joins if x.alias == "customer_address")
    j.latest_by, j.where = LATEST, "customer_address.ADDR_TYPE = 'H'"
    text = f"SELECT src.ORDER_ID FROM SALES.ORDERS src {join_sql(j, spec)}"
    assert sql_problems(text, dialect) == [] and "CRM.CUSTOMER_ADDRESS" in text and "ROW_NUMBER()" in text


# ----- Reviewing and loading -----
def start(main: str | None = None) -> dict:
    files = [("target_schema", ("t.sql", retail("target_schema.sql").data)), ("source_schema", ("s.sql", retail("source_schema.sql").data)),
             *(("source_sample", (r, retail(r).data)) for r in ROWS)]
    r = client.post("/v1/mapping-jobs", files=files, data={"source_table": main} if main else {})
    assert r.status_code == 200, r.text
    return r.json()


def put(job: dict, status: int = 200, only: list[str] | None = None, **changes: dict):
    """Approve every join, with changes to some of them. `only` leaves the others as the agent had them."""
    joins = [{**j, **({"status": "approved"} if only is None or j["alias"] in only else {}), **changes.get(j["alias"], {})}
             for j in job["spec"]["joins"]]
    r = client.put(f"/v1/specs/{job['job_id']}/review", json={"mappings": job["spec"]["mappings"], "joins": joins})
    assert r.status_code == status, r.text
    return {j["alias"]: j for j in r.json()["joins"]} if status == 200 else r.json()["detail"]


def generate(job: dict, status: int = 200, **rules: str):
    decisions = {m["target_column"]: {"decision": "approve"} for m in job["spec"]["mappings"] if m["expression"]}
    decisions |= {c: {"decision": "edit", "expression": e} for c, e in rules.items()}
    r = client.post(f"/v1/specs/{job['job_id']}/reviews", json={"decisions": decisions})
    assert r.status_code == status, r.text
    return r.json()["sql"] if status == 200 else r.json()["detail"]


def load(job: dict) -> tuple[dict, dict]:
    run_ = client.post(f"/v1/specs/{job['job_id']}/validation-runs").json()
    return run_, {c["name"]: c for c in run_["checks"]}


def test_joined_load_with_one_address_per_customer():
    job = start()
    summary = client.get("/v1/mapping-jobs").json()[0]
    assert summary["joined"] == 3 and summary["total"] == 12 + 3
    assert "Decide how to join CRM.CUSTOMER_ADDRESS first" in generate(job, 400)
    after = put(job, customer_address={"latest_by": LATEST, "on": "1 = 1", "confidence": 99, "reviewed_by": "Nobody"})
    address = after["customer_address"]
    assert (address["reviewed_by"], address["confidence"], address["reviewer_decision"], address["warnings"]) == ("Ana Admin", 85, "edit", [])
    assert address["on"] == "customer_address.CUST_ID = src.CUST_ID"
    text = generate(job)
    assert "QUALIFY ROW_NUMBER() OVER (PARTITION BY customer_address.CUST_ID" in text
    result, checks = load(job)
    assert result["passed"], result["checks"]
    assert (result["load"]["rows_read"], result["load"]["rows_loaded"], result["load"]["rows_written"]) == (300, 300, 300)
    assert checks["Join CRM.CUSTOMERS"]["res"] == "Info" and "6 rows of 300 have no match" in checks["Join CRM.CUSTOMERS"]["detail"]
    assert checks["Join REF.STORES"]["res"] == "Pass"
    first = result["preview"]["rows"][1]
    assert first["CUSTOMER_NAME"] and first["STORE_NAME"] and first["CUSTOMER_CITY"]
    log = [(e["action"], e["target"]) for e in client.get("/v1/history", params={"job_id": job["job_id"]}).json()]
    assert ("join.edited", "CRM.CUSTOMER_ADDRESS") in log and ("join.approved", "REF.STORES") in log


def test_repeated_rows_are_caught_and_named():
    job = start()
    put(job)
    generate(job)
    result, checks = load(job)
    assert not result["passed"] and result["load"]["rows_written"] > 300
    assert "CRM.CUSTOMER_ADDRESS has several rows for the same key" in checks["Row count"]["detail"]


def test_filter_and_matching_rows_only():
    job = start()
    after = put(job, customer_address={"where": "ADDR_TYPE = 'H' -- home"}, customers={"kind": "inner"})
    assert after["customer_address"]["where"] == "customer_address.ADDR_TYPE = 'H'"
    assert after["customer_address"]["max_rows"] is None
    assert "INNER JOIN CRM.CUSTOMERS" in generate(job)
    result, checks = load(job)
    assert result["passed"], result["checks"]
    assert (result["load"]["rows_loaded"], result["load"]["rows_filtered"], result["load"]["rows_rejected"]) == (294, 6, 0)
    assert "6 rows of 300 left out" in checks["Join CRM.CUSTOMERS"]["detail"]


def test_a_rejected_join_cannot_be_used():
    job = start()
    put(job, stores={"status": "rejected"}, customer_address={"latest_by": LATEST})
    assert "REF.STORES was not joined" in generate(job, 400)
    assert "stores" not in generate(job, STORE_NAME="NULL", STORE_REGION="'NORTH'")


def test_changed_keys_are_measured_again():
    job = start()
    bad = put(job, only=["stores"], stores={"keys": [{"left": "STATUS", "right": "stores.STORE_CD"}]})["stores"]
    assert bad["match_pct"] == 0 and "100% of rows have no match" in bad["warnings"][0] and bad["confidence"] == 0
    back = put(job, only=[])["stores"]   # undo
    assert back["match_pct"] == 100 and back["status"] == "recommended" and back["reviewed_by"] is None


@pytest.mark.parametrize(("change", "message"), [
    ({"where": "1 = 1); DROP TABLE x; --"}, "cannot be read"),
    ({"where": "customer_address.CITY IN (SELECT CITY FROM other)"}, "must be one condition"),
    ({"where": "src.STATUS = 'A'"}, "not one of its columns"),
    ({"where": "SELECT 1"}, "must be one condition"),
    ({"latest_by": "customers.STATUS"}, "cannot be used"),
    ({"latest_by": "customer_address.CITY"}, "cannot be used"),
    ({"keys": []}, "Choose the key columns"),
    ({"keys": [{"left": "CUST_ID", "right": "stores.STORE_CD"}]}, "one of its own columns"),
    ({"keys": [{"left": "X; DROP", "right": "customer_address.CUST_ID"}]}, "not a source column"),
])
def test_choices_that_are_refused(change, message):
    job = start()
    assert message in put(job, 400, customer_address=change)
    assert client.get(f"/v1/mapping-jobs/{job['job_id']}").json()["revision"] == 0


def test_joins_cannot_go_in_a_circle():
    job = start()
    detail = put(job, 400, customers={"keys": [{"left": "customer_address.CUST_ID", "right": "customers.CUST_ID"}]},
                 customer_address={"keys": [{"left": "customers.CUST_ID", "right": "customer_address.CUST_ID"}]})
    assert "joined to each other" in detail


def test_bare_column_names_in_several_tables_are_explained():
    job = start()
    put(job, customer_address={"latest_by": LATEST})
    generate(job, ORDER_STATUS="STATUS")
    _, checks = load(job)
    assert "STATUS, which is in several tables" in checks["Test load"]["detail"]


def test_rows_for_one_table_can_be_added_again():
    job = start()
    put(job, customer_address={"latest_by": LATEST})
    generate(job)
    samples._held.clear()
    url = f"/v1/mapping-jobs/{job['job_id']}/samples"
    assert client.post(url, files=[("source_sample", (r, retail(r).data)) for r in ROWS[:3]]).status_code == 204
    result, _ = load(job)
    assert result["load"]["needs"] == ["source_sample"] and "sample rows for REF.STORES" in result["load"]["reason"]
    assert client.post(url, files=[("source_sample", ("stores.csv", retail("stores.csv").data))]).status_code == 204
    assert load(job)[0]["load"]["rows_loaded"] == 300


def test_keys_with_spaces_and_different_types():
    files = [("target_schema", ("t.sql", b"CREATE TABLE D.SALE (SALE_ID INT, SHOP_CITY VARCHAR(20))")),
             ("source_schema", ("s.sql", b"CREATE TABLE SALE (SALE_ID INT, SHOP_ID CHAR(5)); CREATE TABLE SHOP (SHOP_ID INT, CITY VARCHAR(20))")),
             ("source_sample", ("sale.csv", b"SALE_ID,SHOP_ID\n1,7  \n2,8  \n3,7  \n")), ("source_sample", ("shop.csv", b"SHOP_ID,CITY\n7,Ayr\n8,Bath\n"))]
    job = client.post("/v1/mapping-jobs", files=files).json()
    j = put(job)["shop"]
    assert j["match_pct"] == 100 and j["on"] == "CAST(shop.SHOP_ID AS STRING) = TRIM(src.SHOP_ID)"
    generate(job)
    result, _ = load(job)
    assert [r["SHOP_CITY"] for r in result["preview"]["rows"]] == ["Ayr", "Bath", "Ayr"]


def test_jobs_made_before_joins_still_open():
    old = Spec.model_validate({**run(JobFiles(sql("CREATE TABLE T (A INT)"), sql("CREATE TABLE S (A INT)"))).model_dump(),
                               "source_tables": [], "joins": []})
    assert old.aliases() == {"src"} and old.tables()[0].name == "S"
    assert TableJoin(table="X", alias="x", keys=[JoinKey(left="A", right="x.A")], status="review").kind == "left"
