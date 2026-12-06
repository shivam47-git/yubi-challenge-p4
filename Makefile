PYTHON ?= python3

.PHONY: run test docker
run:            ## one command: tests + benchmark on sample data (<3 min, stdlib only)
	$(PYTHON) -m pytest -q tests
	cd src && $(PYTHON) -m voiceaudit.bench --calls 20000 --seed 7 --out ../reports/latest.md
test:
	$(PYTHON) -m pytest -q tests
docker:
	docker build -t yubi-p4 . && docker run --rm yubi-p4
