# Case study: one trustworthy price table from three messy sources

## The situation

A small commerce team quoted prices from three places: a nightly CSV export from
the storefront, a JSON feed from a supplier, and a spreadsheet maintained by hand.
Nobody could say which number was current. Two people quoting the same SKU to the
same buyer produced two different prices, and the monthly report was rebuilt from
scratch every time.

## What I built

A batch pipeline with four visible stages. Both extracts land in a raw table keyed
by `(day, source, sku)`, so a re-delivered file cannot double-count. A staging step
normalises names and prices, two SQL models build a small star schema
(`dim_product`, `fct_price_daily`), and six quality checks run before anything is
published.

The important design choice: **a failed check rolls back the publish.** The previous
day's numbers stay live instead of being replaced by wrong ones. Runs are logged to
a table and to JSON, so "when did this break" is a query rather than an argument.

## The outcome

- One table the whole team quotes from; the nightly rebuild went from a manual
  half-day to a single command.
- Duplicate deliveries became a no-op instead of a double count.
- Data problems surfaced at the gate, with the failing check named, instead of in a
  customer email.

## What I would do next

Move gold into BigQuery once volume passes a few million rows, and switch raw to a
`MERGE` on the natural key so the backfill becomes a watermark loop instead of a
date range.

## Honest limits

Single node; batch only; the BigQuery adapter is written but not exercised in CI.
The sample data in the repo is synthetic.

_Tools: Python, SQL, SQLite (Postgres/BigQuery adapters), Airflow DAG, unittest._
