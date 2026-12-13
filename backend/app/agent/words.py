"""Turn column names and descriptions into plain words that can be compared."""
import re
from difflib import SequenceMatcher
from functools import lru_cache

ABBREVIATIONS = {k: v for line in """
ACCT ACCOUNT|ACC ACCOUNT|ACCTNO ACCOUNT NUMBER|ACTV ACTIVE|ADDR ADDRESS|ADR ADDRESS|AMT AMOUNT|APPL APPLICATION
APPT APPOINTMENT|AVG AVERAGE|BAL BALANCE|BDAY BIRTH DATE|BLDG BUILDING|BR BRANCH|BRTH BIRTH|CAT CATEGORY
CCY CURRENCY|CD CODE|CHG CHARGE|CMT COMMENT|CNT COUNT|CNTRY COUNTRY|CO COMPANY|CONTR CONTRACT|CRE CREATED
CRT CREATED|CRTD CREATED|CTRY COUNTRY|CTY CITY|CUR CURRENCY|CURR CURRENCY|CUST CUSTOMER|DEPT DEPARTMENT
DESC DESCRIPTION|DESCR DESCRIPTION|DISC DISCOUNT|DLVRY DELIVERY|DOB BIRTH DATE|DOJ HIRE DATE|DSCR DESCRIPTION
DT DATE|DTE DATE|DTM TIMESTAMP|DTTM TIMESTAMP|DATETIME TIMESTAMP|DIV DIVISION|EFF EFFECTIVE|EML EMAIL|EMP EMPLOYEE
EXP EXPIRY|EXT EXTERNAL|FLG FLAG|FNAME FIRST NAME|FN FIRST NAME|FST FIRST|FRST FIRST|GNDR GENDER|GRP GROUP|HIREDT HIRE DATE
HDR HEADER|IDENTIFIER ID|IDENT ID|IND INDICATOR|INV INVOICE|INVC INVOICE|ITM ITEM|LN LAST NAME|LNAME LAST NAME
LOC LOCATION|LST LAST|MAIL EMAIL|MGR MANAGER|MI MIDDLE INITIAL|MKT MARKET|MNAME MIDDLE NAME|MOB MOBILE|MOD MODIFIED|MTH MONTH
NBR NUMBER|NM NAME|NO NUMBER|NUM NUMBER|OFF OFFICE|ORD ORDER|ORG ORGANIZATION|PCT PERCENT|PERC PERCENT
PH PHONE|PHN PHONE|PMT PAYMENT|PREM PREMIUM|PROD PRODUCT|PRC PRICE|PRD PRODUCT|PSTL POSTAL|PYMT PAYMENT|QTY QUANTITY
REF REFERENCE|REG REGION|REGN REGION|REP REPRESENTATIVE|SAL SALARY|SEQ SEQUENCE|SEX GENDER|SHP SHIP|SLS SALES|SRC SOURCE
ST STATE|STAT STATUS|STRT START|STS STATUS|SUPV SUPERVISOR|SURNAME LAST NAME|SYS SYSTEM|TEL PHONE|TELEPHONE PHONE
TEMP TEMPERATURE|TERM TERMINATION|TM TIME|TOT TOTAL|TRAN TRANSACTION|TRANS TRANSACTION|TRX TRANSACTION|TS TIMESTAMP|TXN TRANSACTION
TYP TYPE|TZ TIMEZONE|UOM UNIT MEASURE|UPD UPDATED|UPDT UPDATED|USR USER|VAL VALUE|VEND VENDOR|VND VENDOR|WHSE WAREHOUSE
WT WEIGHT|YR YEAR|ZIP POSTAL CODE|ZIPCODE POSTAL CODE|POSTCODE POSTAL CODE|MOBILE PHONE|CELL PHONE|FAMILY LAST|GIVEN FIRST
""".strip().splitlines() for pair in line.split("|") for k, v in [pair.split(" ", 1)]}
# Words that mean nearly the same in a column name.
SIMILAR = {frozenset(p.split()): s for p, s in {
    "CATEGORY TYPE": .8, "CATEGORY CLASS": .8, "CLASS TYPE": .8, "CATEGORY GROUP": .6, "SEGMENT CATEGORY": .7,
    "ID NUMBER": .7, "ID KEY": .6, "ID CODE": .5, "NUMBER CODE": .4, "TIMESTAMP DATE": .8, "TIMESTAMP TIME": .8,
    "TOTAL AMOUNT": .5, "AMOUNT VALUE": .7, "QUANTITY COUNT": .8, "QUANTITY NUMBER": .5, "PRICE COST": .6,
    "PRICE AMOUNT": .5, "SALARY PAY": .9, "SALARY COMPENSATION": .8, "UPDATED MODIFIED": 1, "UPDATED CHANGED": .9,
    "CREATED ADDED": .8, "START EFFECTIVE": .7, "START HIRE": .6, "JOIN HIRE": .8, "END EXPIRY": .8,
    "END TERMINATION": .7, "STATE PROVINCE": .8, "DESCRIPTION NAME": .5, "DESCRIPTION TEXT": .6, "NOTES COMMENT": .9,
    "VENDOR SUPPLIER": .95, "CLIENT CUSTOMER": .9, "STAFF EMPLOYEE": .9, "WORKER EMPLOYEE": .9, "FLAG INDICATOR": 1,
    "COMPANY ORGANIZATION": .7, "SHIP DELIVERY": .6, "TITLE POSITION": .8, "JOB POSITION": .7, "SUPERVISOR MANAGER": .9,
    "PRODUCT ITEM": .7, "LOCATION SITE": .8, "CITY TOWN": .9, "PERCENT RATE": .6, "STOCK HAND": .8, "STOCK INVENTORY": .9,
}.items()}
STOP = {"A", "AN", "AND", "AS", "AT", "BY", "FOR", "FROM", "IN", "IS", "IT", "OF", "ON", "OR", "THE", "TO", "WAS",
        "WITH", "WHETHER", "WHEN", "HAS"}
# Words that say how a value is stored, not what it is.
WEAK = {"NUMBER": .6, "CODE": .4, "FLAG": .15, "INDICATOR": .15, "IS": .15, "HAS": .15, "MASKED": .1, "VALUE": .5,
        "DATE": .7, "TIMESTAMP": .7, "NAME": .8, "SOURCE": .5, "THE": 0, "OF": 0}
VOCABULARY = (set(ABBREVIATIONS) | {w for v in ABBREVIATIONS.values() for w in v.split()}
              | {w for pair in SIMILAR for w in pair})
SHORT_ENDINGS = {"ID", "NO", "CD", "DT", "NM", "TS"}


@lru_cache(maxsize=20_000)
def words(text: str) -> tuple[str, ...]:
    """CUST_ID, custId and CUSTID all give (CUSTOMER, ID)."""
    text = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", text)
    parts = re.findall(r"[A-Z]+|\d+", re.sub(r"([A-Za-z])(\d)", r"\1 \2", text).upper())
    out: list[str] = []
    for part in parts:
        for piece in ([part] if part in VOCABULARY else _split(part) or [part]):
            out += ABBREVIATIONS.get(piece, piece).split()
    return tuple(dict.fromkeys(out))


def _split(word: str) -> list[str] | None:
    """CUSTNO -> CUST + NO, when every piece is a known word."""
    for i in range(len(word) - 2, 2, -1):
        head, tail = word[:i], word[i:]
        if head in VOCABULARY and len(head) >= 3:
            if (tail in VOCABULARY and len(tail) >= 3) or tail in SHORT_ENDINGS:
                return [head, tail]
            if len(tail) > 3 and (rest := _split(tail)):
                return [head, *rest]
    return None


@lru_cache(maxsize=100_000)
def word_score(a: str, b: str) -> float:
    if a == b:
        return 1.0
    if (known := SIMILAR.get(frozenset((a, b)))) is not None:
        return known
    if a.isdigit() or b.isdigit():
        return 0.0
    short, long = sorted((a, b), key=len)
    if len(short) >= 3:
        if long.startswith(short):   # SHIP and SHIPPED, CORP and CORPORATE
            return .9
        bones = long[0] + re.sub(r"[AEIOU]", "", long[1:])
        if not re.search(r"[AEIOU]", short[1:]) and bones.startswith(short):   # BRNCH and BRANCH
            return .85
        if (short[-1] == long[-1] and not re.search(r"[AEIOU]", short[1:])
                and re.search(".*".join(short), bones)):   # RPTD and REPORTED
            return .8
    ratio = SequenceMatcher(None, a, b).ratio()
    return ratio if ratio >= .85 else 0.0


def overlap(a: tuple[str, ...], b: tuple[str, ...], weights: dict[str, float]) -> float:
    """Weighted share of words the two lists have in common, 0 to 1."""
    def weight(w: str) -> float:
        return weights.get(w, 1.0) * WEAK.get(w, 1.0)

    def covered(xs: tuple[str, ...], ys: tuple[str, ...]) -> float:
        return sum(weight(x) * max((word_score(x, y) for y in ys), default=0.0) for x in xs)

    size = sum(map(weight, a)) + sum(map(weight, b))
    return round((covered(a, b) + covered(b, a)) / size, 2) if size else 0.0
