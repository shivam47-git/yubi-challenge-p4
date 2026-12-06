.PHONY: run test docker
run:            ## one command: tests + benchmark on sample data (<3 min, stdlib only)
	cd src && python3 -m voiceaudit.bench --calls 20000 --seed 7 --out ../reports/latest.md
test:
	python3 -m pytest -q tests
docker:
	docker build -t yubi-p4 . && docker run --rm yubi-p4
