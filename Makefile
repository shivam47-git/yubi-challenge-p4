PYTHON ?= python3

.PHONY: run test demo docker
run:            ## one command: tests + benchmark on sample data (<3 min, stdlib only)
	$(PYTHON) -m pytest -q tests
	cd src && $(PYTHON) -m voiceaudit.bench --calls 20000 --seed 7 --out ../reports/latest.md
test:
	$(PYTHON) -m pytest -q tests
demo:
	cd src && $(PYTHON) -m voiceaudit.cli ../data/sample_calls.jsonl
docker:
	docker build -t yubi-p4 . && docker run --rm yubi-p4
