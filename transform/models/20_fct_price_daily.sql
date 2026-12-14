-- Daily price fact, one row per (day, sku).
DROP TABLE IF EXISTS fct_price_daily;
CREATE TABLE fct_price_daily AS
SELECT
    ingest_date,
    sku,
    ROUND(AVG(price), 2) AS avg_price,
    COUNT(*)             AS observations
FROM stg_products
WHERE price IS NOT NULL AND price > 0
GROUP BY ingest_date, sku;
