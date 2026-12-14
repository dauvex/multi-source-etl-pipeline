.PHONY: run test clean
run:
	python -m scripts.run_local
test:
	python -m unittest discover -s tests -v
clean:
	rm -rf build runs __pycache__
