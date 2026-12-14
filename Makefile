.PHONY: run test lint backfill report clean

PY ?= python

run:
	$(PY) -m scripts.run_local

test:
	$(PY) -m unittest discover -s tests -v

lint:
	$(PY) -m compileall -q core ingestion transform quality load scripts
	$(PY) -m ruff check . || echo "ruff not installed: pip install ruff"

backfill:
	$(PY) -m scripts.backfill --start $(START) --end $(END)

report:
	$(PY) -m scripts.report --limit 5

clean:
	rm -rf build runs __pycache__ core/__pycache__ ingestion/__pycache__ \
	       transform/__pycache__ quality/__pycache__ load/__pycache__ \
	       scripts/__pycache__ tests/__pycache__