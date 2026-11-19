PYTHON ?= python3
TYPST ?= typst

.PHONY: all data

all: report.pdf

data:
	$(PYTHON) generate_results.py

results.json: generate_results.py ../src/simulation.py
	$(PYTHON) generate_results.py

report.pdf: report.typ results.json images/comparison.png images/capacity.png $(wildcard template/*.typ) $(wildcard template/images/*)
	$(TYPST) compile --no-pdf-tags --root .. report.typ
