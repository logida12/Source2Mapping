from app.agent.matcher import name_score
from app.agent.profiler import profile_column
from app.agent.types import data_fit


def test_name_abbreviations():
    assert name_score("FNAME", "FIRST_NAME") == 1.0
    assert name_score("ACCT_BAL", "ACCOUNT_BALANCE") == 1.0


def test_profile_dates():
    p = profile_column("DOB", "CHAR(8)", ["19850101", "19900215", "00000000"])
    assert p.patterns[0].pattern == "yyyyMMdd"
    assert p.pii_class == "Personal"


def test_data_fit():
    assert data_fit("VARCHAR(20)", "DECIMAL(18, 2)", "decimal") == 1.0
    assert data_fit("VARCHAR(12)", "DATE", "letter + digits") == 0.0
