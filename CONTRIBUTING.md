# Working on this repo

The demo runs on the standard library alone, so setup is one command:

```bash
git clone https://github.com/dauvex/multi-source-etl-pipeline
cd multi-source-etl-pipeline
python -m scripts.run_local      # builds build/warehouse.db from data/sample
python -m unittest discover -s tests -v
```

Python 3.10 or newer. No virtualenv is required to run the tests, but use one if
you want to install the optional Postgres or BigQuery extras.

## The three loops

| You changed | Run |
|---|---|
| a module under `core/`, `ingestion/`, `transform/`, `quality/`, `load/` | `python -m unittest discover -s tests -v` |
| `config/pipeline.json` | `python -m scripts.run_local` and read the four stage lines |
| a model under `transform/models/` | `python -m scripts.run_local`, then check `[3/4]` and `[4/4]` |

`make test` and `make run` are the same commands with less typing. `make lint`
byte-compiles every module and runs `ruff` if it is installed.

## Adding a quality check

1. Write a function in `quality/checks.py` that takes `CheckContext` and returns
   `(passed, detail)`. Read thresholds from `ctx.thresholds`, never hard-code a
   number that an operator might want to change.
2. Append it to the `CHECKS` tuple. Order is the order it appears in the report.
3. Add a unit test in `tests/test_checks.py` that breaks exactly one rule. The
   helpful tests there build a clean set of tables and then corrupt one row.
4. If the check needs a new number, add it to `Thresholds` in `core/config.py`
   with a default that keeps the demo green, and document it in
   `config/pipeline.json`.

A check that raises `sqlite3.Error` is reported as a failure with the exception
text, not swallowed. Keep it that way: a gate that silently passes is worse than
no gate.

## Adding a source feed

1. Add an entry to `sources` in `config/pipeline.json`. `key_columns` is the
   ordered list of columns that identify a row; the first non-empty one wins.
2. Put the file in `data/sample/` if it is small enough to ship, or point
   `path` at an absolute/relative location and mark the feed `"required": false`
   so a missing file does not break a fresh clone.
3. If the format is unusual, extend `ingestion/sources.py` and add the reader to
   `KNOWN_FORMATS` in `core/config.py`.

CSV, JSONL (plain or gzipped), a JSON array or `{"items": [...]}`, and an HTTP
endpoint are already handled by `ingestion/detect.py`.

## Style

- Standard library only in the default path. Anything with a dependency stays
  behind an adapter (`load/warehouse.py`) and out of `requirements.txt`.
- Type hints on public functions, docstrings that explain *why* rather than
  restating the signature.
- Tests use `unittest`, not `pytest`, so the suite runs with no install.
- Keep the four-stage output (`[1/4] land` ...) intact. People read it.

## Commits

One logical change per commit, imperative subject line, no ticket numbers. If a
commit changes a threshold or a check, say so in the body and explain what
prompted it.