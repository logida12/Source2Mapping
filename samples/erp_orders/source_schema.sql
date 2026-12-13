CREATE TABLE ERP.SO_HDR (
  ORD_NO      VARCHAR(20)  NOT NULL COMMENT 'Sales order number',
  CUSTNO      VARCHAR(12)  COMMENT 'Customer number',
  ORD_DT      VARCHAR(10)  COMMENT 'Order date',
  SHIP_DT     VARCHAR(10)  COMMENT 'Date the order shipped',
  TOT_AMT     VARCHAR(15)  COMMENT 'Order total amount',
  CURR        CHAR(3)      COMMENT 'Currency code',
  ITEM_QTY    VARCHAR(6)   COMMENT 'Number of items',
  SHIP_CTRY   CHAR(2)      COMMENT 'Ship to country code',
  EMAIL       VARCHAR(80)  COMMENT 'Contact email',
  PAID_FLG    CHAR(1)      COMMENT 'Paid Y or N',
  SLS_REP     VARCHAR(30)  COMMENT 'Sales representative',
  INT_NOTES   VARCHAR(500) COMMENT 'Internal notes'
);
