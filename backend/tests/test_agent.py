"""The agent on whole tables: two sample sets and two made-up domains."""
from pathlib import Path

import pytest

from app.agent.inputs import File, InputError, PastMapping, read_table
from app.agent.matcher import data_fit, name_score
from app.agent.pipeline import JobFiles, run
from app.agent.profiler import pii_class, profile_column
from app.agent.rules import choose_rule, translate
from app.agent.sqlgen import render_insert, sql_problems

SAMPLES = Path(__file__).resolve().parents[2] / "samples"


def sample(folder: str, name: str) -> File:
    return File(name, (SAMPLES / folder / name).read_bytes())


def sql(text: str, name: str = "t.sql") -> File:
    return File(name, text.encode())


def crm(**extra) -> JobFiles:
    return JobFiles(sample("crm_customer", "target_schema.sql"), sample("crm_customer", "source_schema.sql"), **extra)


def orders() -> JobFiles:
    s = "erp_orders"
    return JobFiles(sample(s, "target_schema.sql"), sample(s, "source_schema.sql"),
                    sample(s, "source_sample.csv"), reference=sample(s, "ref_country.csv"))


def by_target(spec) -> dict:
    return {m.target_column: m for m in spec.mappings}


def sources(spec) -> dict:
    return {m.target_column: m.source_columns for m in spec.mappings}


def test_customer_sample():
    s = "crm_customer"
    spec = run(crm(source_sample=sample(s, "source_sample.csv"), history=sample(s, "history.csv"),
                   reference=sample(s, "ref_customer_type.csv"), reference_name="REF.REF_CUSTOMER_TYPE",
                   source_system="CRM"))
    assert sources(spec) == {
        "CUSTOMER_KEY": [], "CUSTOMER_ID": ["CUST_ID"], "FIRST_NAME": ["FNAME"], "LAST_NAME": ["LNAME"],
        "BIRTH_DATE": ["DOB"], "MASKED_SSN": ["SSN_NO"], "ACCOUNT_BALANCE": ["ACCT_BAL"],
        "CUSTOMER_CATEGORY": ["CUST_TYP"], "RISK_CATEGORY": [], "SOURCE_SYSTEM_CD": [], "LOAD_TS": []}
    m = by_target(spec)
    assert m["BIRTH_DATE"].expression == (
        "CASE WHEN src.DOB = '00000000' THEN NULL ELSE TO_DATE(src.DOB, 'yyyyMMdd') END")
    assert m["MASKED_SSN"].status == "review" and m["MASKED_SSN"].rule_type == "masking"
    assert m["CUSTOMER_CATEGORY"].rule_type == "lookup"
    assert "XX, Z1, Z4 are missing from REF.REF_CUSTOMER_TYPE" in m["CUSTOMER_CATEGORY"].warnings[0]
    assert m["RISK_CATEGORY"].status == "gap"
    assert m["CUSTOMER_ID"].evidence
    assert spec.unused_source_columns == ["BRANCH_CD", "EMAIL_ADDR", "CREATED_TS"]


def test_orders_sample_is_not_the_customer_sample():
    spec = run(orders())
    assert (spec.source_table, spec.target_table) == ("ERP.SO_HDR", "DW.FACT_ORDER")
    assert sources(spec) == {
        "ORDER_SK": [], "ORDER_NUMBER": ["ORD_NO"], "CUSTOMER_NUMBER": ["CUSTNO"], "ORDER_DATE": ["ORD_DT"],
        "SHIPPED_DATE": ["SHIP_DT"], "TOTAL_AMOUNT": ["TOT_AMT"], "CURRENCY_CODE": ["CURR"],
        "ITEM_QUANTITY": ["ITEM_QTY"], "COUNTRY_NAME": ["SHIP_CTRY"], "CONTACT_EMAIL": ["EMAIL"],
        "IS_PAID": ["PAID_FLG"], "DISCOUNT_PCT": [], "SOURCE_SYSTEM": [], "ETL_LOAD_DATE": []}
    m = by_target(spec)
    assert m["ORDER_DATE"].expression == "TO_DATE(src.ORD_DT, 'MM/dd/yyyy')"
    assert m["SOURCE_SYSTEM"].expression == "'ERP'" and m["SOURCE_SYSTEM"].status == "review"
    for row in spec.mappings:
        row.status = "approved"
    assert sql_problems(render_insert(spec), spec.dialect) == []


def test_lookalike_columns_and_other_dialects():
    spec = run(JobFiles(
        sql("""CREATE TABLE EDW.DIM_EMPLOYEE (EMPLOYEE_ID NUMBER(9), FULL_NAME VARCHAR(100), HOME_PHONE VARCHAR(20),
               WORK_PHONE VARCHAR(20), ADDRESS_LINE_1 VARCHAR(9), ADDRESS_LINE_2 VARCHAR(9), MANAGER_ID NUMBER(9),
               IS_ACTIVE BOOLEAN, COST_CENTER VARCHAR(10), DW_INSERT_TS TIMESTAMP_NTZ)"""),
        sql("""CREATE TABLE [hr].[Emp] ([EmpID] INT IDENTITY(1,1) NOT NULL, [FirstName] NVARCHAR(50),
               [LastName] NVARCHAR(50), [HomePhone] VARCHAR(20), [WorkPhone] VARCHAR(20), [Addr1] NVARCHAR(9),
               [Addr2] NVARCHAR(9), [MgrEmpID] INT, [ActiveFlg] BIT, [ShoeSize] INT)""")))
    assert sources(spec) == {
        "EMPLOYEE_ID": ["EmpID"], "FULL_NAME": ["FirstName", "LastName"], "HOME_PHONE": ["HomePhone"],
        "WORK_PHONE": ["WorkPhone"], "ADDRESS_LINE_1": ["Addr1"], "ADDRESS_LINE_2": ["Addr2"],
        "MANAGER_ID": ["MgrEmpID"], "IS_ACTIVE": ["ActiveFlg"], "COST_CENTER": [], "DW_INSERT_TS": []}


def test_without_sample_rows_conversions_need_review():
    m = by_target(run(crm()))
    for column in ("BIRTH_DATE", "ACCOUNT_BALANCE"):
        assert m[column].status == "review"
        assert "No sample rows" in m[column].warnings[0]


def test_dirty_values_are_reported():
    spec = run(JobFiles(
        sql("CREATE TABLE t (claim_number varchar(12) NOT NULL, policy_number varchar(8), loss_date date, "
            "reported_date date, gross_amount numeric(8,2), net_amount numeric(10,2), deductible_amount numeric(10,2))"),
        sql("CREATE TABLE c.s (clm_no varchar(20), pol_no varchar(20), loss_dt varchar(10), rptd_dt varchar(8), "
            "gross_amt varchar(20), net_amt varchar(20), deduct_amt varchar(20))"),
        File("s.csv", b'CLM_NO,POL_NO,LOSS_DT,RPTD_DT,GROSS_AMT,NET_AMT,DEDUCT_AMT\n'
                      b'C1,P123456789,03/04/2025,20250105,"1,234,567.50",100.555,n/a\n'
                      b'C2,P2,05/06/2025,20250110,"2,000.00",5.25,10\n,P3,07/08/2025,00000000,"3,000.00",7,20.5\n')))
    m = by_target(spec)
    for column, text in {"claim_number": "source values are empty", "policy_number": "too short",
                         "loss_date": "order is unclear", "gross_amount": "overflows", "net_amount": "rounds",
                         "deductible_amount": "not numeric"}.items():
        assert any(text in w for w in m[column].warnings), (column, m[column].warnings)
        assert m[column].status == "review"
    assert m["reported_date"].source_columns == ["rptd_dt"]
    assert "REPLACE(src.gross_amt, ',', '')" in m["gross_amount"].expression


def test_past_mappings_raise_confidence():
    before = by_target(run(orders()))["ORDER_NUMBER"]
    files = orders()
    files.library = [PastMapping("Old project", "ORD_NO", "ORDER_NUMBER")]
    after = by_target(run(files))["ORDER_NUMBER"]
    assert after.confidence > before.confidence
    assert after.evidence == ["Old project: ORD_NO -> ORDER_NUMBER"]


def test_personal_values_stay_out_of_the_spec():
    for column, value in (("SSN_NO", "912345678"), ("DOB", "19850101"), ("X1", "a@example.com")):
        p = profile_column(column, "VARCHAR(20)", [value, value])
        assert p.pii_class and p.min is None and p.max is None and p.distinct_codes is None
    assert pii_class("PRODUCT_NAME") is None


def test_names():
    assert name_score("FNAME", "FIRST_NAME") == 1.0
    assert name_score("ACCT_BAL", "ACCOUNT_BALANCE") == 1.0
    assert name_score("custNo", "CUSTOMER_NUMBER") == 1.0
    assert name_score("CUST_TYP", "RISK_CATEGORY") < .5


def test_profile_dates():
    p = profile_column("DOB", "CHAR(8)", ["19850101", "19900215", "00000000", " "])
    assert [x.pattern for x in p.patterns] == ["yyyyMMdd", "placeholder 00000000"]
    assert p.null_pct == 25
    assert profile_column("D", "TEXT", ["25/01/2025", "02/03/2025"]).patterns[0].pattern == "dd/MM/yyyy"
    # One impossible or day-first value does not change how the others are read.
    for odd in ("31/31/2025", "25/01/2025"):
        values = ["02/19/2025", "03/28/2025", odd, "04/05/2025"]
        assert profile_column("D", "TEXT", values).patterns[0].pattern == "MM/dd/yyyy"
        assert "25.0% of values do not fit MM/dd/yyyy" in choose_rule(
            "D", profile_column("D", "TEXT", values), "DATE", values).warnings


def test_data_fit():
    assert data_fit("VARCHAR(20)", "DECIMAL(18, 2)", "decimal") == 1.0
    assert data_fit("VARCHAR(12)", "DATE", "letter + digits") == 0.0


def test_odd_names_are_quoted_and_text_is_escaped():
    rule = choose_rule("order", profile_column("weird col", "STRING", []), "STRING")
    assert rule.expression == "src.order"
    assert choose_rule("weird col", profile_column("x", "STRING", []), "STRING").expression == "src.`weird col`"
    spec = run(crm(source_system="O'Neil"))
    assert sql_problems(f"SELECT {by_target(spec)['SOURCE_SYSTEM_CD'].expression}", "databricks") == []


def test_translate():
    assert "STRFTIME" not in translate("TO_DATE(src.D, 'yyyyMMdd')", "snowflake")
    assert sql_problems("SELECT " + translate("TO_DATE(src.D, 'yyyyMMdd')", "snowflake"), "snowflake") == []


def test_schema_csv_and_comments():
    t = read_table(File("cols.csv", b"column_name,data_type,nullable,description\nA,varchar2(5),N,Code\n"), "Target")
    c = t.columns[0]
    assert (t.name, c.name, c.data_type, c.nullable, c.description) == ("COLS", "A", "VARCHAR(5)", False, "Code")
    t = read_table(sql("CREATE TABLE a.b (x int, CONSTRAINT pk PRIMARY KEY (x)); COMMENT ON COLUMN a.b.x IS 'Hi';"), "S")
    assert t.columns[0].description == "Hi" and not t.columns[0].nullable


@pytest.mark.parametrize(("files", "message"), [
    ({"target_schema": sql("hello")}, "no CREATE TABLE"),
    ({"target_schema": sql("CREATE TABLE a (x INT); CREATE TABLE b (y INT)")}, "one table at a time"),
    ({"target_schema": sql("CREATE TABLE a (x INT)")}, "Add a source schema"),
    ({"target_schema": File("a.csv", b"column,type\nx,DROP TABLE y")}, "unknown data type"),
    ({"target_schema": sql("CREATE TABLE a (x INT)"), "source_schema": sql("CREATE TABLE b (x INT)"),
      "source_sample": File("s.csv", b"q,r\n1,2\n")}, "none of the columns"),
    ({"target_schema": sql("CREATE TABLE a (x INT)"), "source_schema": sql("CREATE TABLE b (x INT)"),
      "reference": File("r.csv", b"a,b\n1,2\n"), "reference_name": "x; DROP TABLE y"}, "SCHEMA.TABLE"),
])
def test_bad_files_explain_the_problem(files, message):
    with pytest.raises(InputError, match=message):
        run(JobFiles(**files))
