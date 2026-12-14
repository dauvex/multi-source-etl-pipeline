"""Silver layer: parse raw JSON into typed columns."""
from __future__ import annotations

import json
import sqlite3

STAGING_DDL = """
DROP TABLE IF EXISTS stg_products;
CREATE TABLE stg_products AS
SELECT
    raw.ingest_date                                              AS ingest_date,
    raw.source                                                   AS source,
    raw.natural_key                                              AS sku,
    lower(trim(COALESCE(json_extract(raw.payload, '$.name'),
                        json_extract(raw.payload, '$.title'), '')))  AS name_norm,
    CAST(json_extract(raw.payload, '$.price') AS REAL)            AS price,
    UPPER(COALESCE(json_extract(raw.payload, '$.currency'), 'USD')) AS currency,
    raw.payload                                                  AS payload
FROM raw_products AS raw
WHERE json_valid(raw.payload);
"""


def build(conn: sqlite3.Connection) -> int:
    """(Re)build stg_products. Falls back to Python parsing if JSON1 is unavailable."""
    try:
        conn.executescript(STAGING_DDL)
    except sqlite3.OperationalError:
        _build_python_side(conn)
    row = conn.execute("SELECT COUNT(*) FROM stg_products").fetchone()
    conn.commit()
    return int(row[0])


def _build_python_side(conn: sqlite3.Connection) -> None:
    conn.execute("DROP TABLE IF EXISTS stg_products")
    conn.execute(
        "CREATE TABLE stg_products (ingest_date TEXT, source TEXT, sku TEXT,"
        " name_norm TEXT, price REAL, currency TEXT, payload TEXT)"
    )
    rows = conn.execute("SELECT ingest_date, source, natural_key, payload FROM raw_products").fetchall()
    out = []
    for ingest_date, source, sku, payload in rows:
        try:
            doc = json.loads(payload)
        except json.JSONDecodeError:
            continue
        name = (doc.get("name") or doc.get("title") or "").strip().lower()
        price = doc.get("price")
        out.append((ingest_date, source, sku, name,
                    float(price) if price not in (None, "") else None,
                    (doc.get("currency") or "USD").upper(), payload))
    conn.executemany("INSERT INTO stg_products VALUES (?,?,?,?,?,?,?)", out)
