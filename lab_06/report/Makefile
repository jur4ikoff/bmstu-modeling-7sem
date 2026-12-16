TYPST ?= typst

.PHONY: all

all: report.pdf

report.pdf: report.typ results.json $(wildcard template/*.typ) $(wildcard template/images/*)
	$(TYPST) compile --no-pdf-tags report.typ
