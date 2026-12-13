CREATE TABLE DW.FACT_ORDER (
  ORDER_SK         BIGINT GENERATED ALWAYS AS IDENTITY COMMENT 'Surrogate key',
  ORDER_NUMBER     VARCHAR(20) NOT NULL COMMENT 'Order number from the source system',
  CUSTOMER_NUMBER  VARCHAR(12) NOT NULL COMMENT 'Customer number',
  ORDER_DATE       DATE          COMMENT 'Date the order was placed',
  SHIPPED_DATE     DATE          COMMENT 'Date the order shipped',
  TOTAL_AMOUNT     DECIMAL(12, 2) COMMENT 'Total order amount',
  CURRENCY_CODE    CHAR(3)       COMMENT 'Currency of the order',
  ITEM_QUANTITY    INT           COMMENT 'Number of items in the order',
  COUNTRY_NAME     VARCHAR(50)   COMMENT 'Country the order ships to',
  CONTACT_EMAIL    VARCHAR(80)   COMMENT 'Masked contact email',
  IS_PAID          BOOLEAN       COMMENT 'Whether the order is paid',
  DISCOUNT_PCT     DECIMAL(5, 2) COMMENT 'Discount percent',
  SOURCE_SYSTEM    VARCHAR(10)   COMMENT 'Source system code',
  ETL_LOAD_DATE    DATE          COMMENT 'Load date'
);
