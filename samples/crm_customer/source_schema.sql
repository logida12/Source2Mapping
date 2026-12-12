CREATE TABLE CRM.CUSTOMER_MASTER (
  CUST_ID    VARCHAR(12) COMMENT 'Customer id',
  FNAME      VARCHAR(40) COMMENT 'Customer first name',
  LNAME      VARCHAR(40) COMMENT 'Customer last name',
  DOB        CHAR(8)     COMMENT 'Date of birth yyyyMMdd',
  SSN_NO     CHAR(9)     COMMENT 'Social security number',
  ACCT_BAL   VARCHAR(20) COMMENT 'Current account balance',
  CUST_TYP   CHAR(2)     COMMENT 'Customer type code',
  BRANCH_CD  CHAR(4)     COMMENT 'Home branch',
  EMAIL_ADDR VARCHAR(80) COMMENT 'Email address',
  CREATED_TS TIMESTAMP   COMMENT 'Record created'
);
