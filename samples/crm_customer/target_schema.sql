CREATE TABLE DW.DIM_CUSTOMER (
  CUSTOMER_KEY      BIGINT GENERATED ALWAYS AS IDENTITY COMMENT 'Surrogate key',
  CUSTOMER_ID       VARCHAR(12) NOT NULL COMMENT 'Customer identifier from the source system',
  FIRST_NAME        VARCHAR(50)  COMMENT 'Customer first name',
  LAST_NAME         VARCHAR(50)  COMMENT 'Customer last name',
  BIRTH_DATE        DATE         COMMENT 'Customer date of birth',
  MASKED_SSN        CHAR(11)     COMMENT 'Social security number masked to last 4 digits',
  ACCOUNT_BALANCE   DECIMAL(18, 2) COMMENT 'Current account balance',
  CUSTOMER_CATEGORY VARCHAR(30)  COMMENT 'Customer category name',
  RISK_CATEGORY     VARCHAR(10) NOT NULL COMMENT 'Risk tier HIGH, MEDIUM or LOW',
  SOURCE_SYSTEM_CD  VARCHAR(10)  COMMENT 'Source system code',
  LOAD_TS           TIMESTAMP    COMMENT 'Load timestamp'
);
