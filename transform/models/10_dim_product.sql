-- One row per SKU: canonical name and currency.
DROP TABLE IF EXISTS dim_product;
CREATE TABLE dim_product AS
SELECT
    sku,
    MIN(name_norm) AS name_norm,
    MIN(currency)  AS currency
FROM stg_products
WHERE sku IS NOT NULL
GROUP BY sku;
