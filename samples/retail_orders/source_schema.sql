CREATE TABLE CRM.CUSTOMERS (
  CUST_ID      VARCHAR(10)  NOT NULL COMMENT 'Customer identifier',
  FNAME        VARCHAR(30)  COMMENT 'First name',
  LNAME        VARCHAR(30)  COMMENT 'Last name',
  EMAIL        VARCHAR(80)  COMMENT 'Email address',
  SEGMENT      VARCHAR(20)  COMMENT 'Marketing segment',
  STATUS       VARCHAR(10)  COMMENT 'Customer status',
  PRIMARY KEY (CUST_ID)
);
CREATE TABLE CRM.CUSTOMER_ADDRESS (
  CUST_ID      VARCHAR(10)  NOT NULL COMMENT 'Customer identifier',
  ADDR_TYPE    CHAR(1)      COMMENT 'H home, W work',
  CITY         VARCHAR(40)  COMMENT 'City',
  POSTCODE     VARCHAR(10)  COMMENT 'Postal code',
  UPDATED_DT   VARCHAR(8)   COMMENT 'Last updated date'
);
CREATE TABLE SALES.ORDERS (
  ORDER_ID     VARCHAR(12)  NOT NULL COMMENT 'Order number',
  CUST_ID      VARCHAR(10)  COMMENT 'Customer who placed the order',
  STORE_CD     VARCHAR(6)   COMMENT 'Store code',
  ORDER_DT     VARCHAR(8)   COMMENT 'Date the order was placed',
  AMT          VARCHAR(12)  COMMENT 'Order amount',
  STATUS       VARCHAR(10)  COMMENT 'Order status'
);
CREATE TABLE REF.STORES (
  STORE_CD     VARCHAR(6)   NOT NULL COMMENT 'Store code',
  STORE_NM     VARCHAR(40)  COMMENT 'Store name',
  REGION       VARCHAR(20)  COMMENT 'Sales region',
  OPENED_DT    DATE         COMMENT 'Opening date'
);
