CREATE TABLE DW.FACT_ORDER (
  ORDER_KEY        BIGINT GENERATED ALWAYS AS IDENTITY COMMENT 'Surrogate key',
  ORDER_NUMBER     VARCHAR(12) NOT NULL COMMENT 'Order number',
  ORDER_DATE       DATE          COMMENT 'Date the order was placed',
  ORDER_AMOUNT     DECIMAL(12, 2) COMMENT 'Order amount',
  ORDER_STATUS     VARCHAR(10)   COMMENT 'Order status',
  CUSTOMER_ID      VARCHAR(10)   COMMENT 'Customer identifier',
  CUSTOMER_NAME    VARCHAR(61)   COMMENT 'Full name of the customer',
  CUSTOMER_SEGMENT VARCHAR(20)   COMMENT 'Marketing segment of the customer',
  CUSTOMER_CITY    VARCHAR(40)   COMMENT 'City the customer lives in',
  STORE_NAME       VARCHAR(40)   COMMENT 'Store name',
  STORE_REGION     VARCHAR(20)   COMMENT 'Sales region of the store',
  LOAD_TS          TIMESTAMP     COMMENT 'Load time'
);
