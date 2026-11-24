# Локальне відтворення кроків пайплайна (ті самі команди, що й у ml-pipeline.yml)
EPOCHS ?= 2
DATA   ?= $(CURDIR)/data
GIT_COMMIT := $(shell git rev-parse --short HEAD 2>/dev/null || echo unknown)

.PHONY: lint trainer train runtime run stop verify bench report test all clean

lint:
	ruff check src/ scripts/ tests/

trainer:
	docker build --target trainer -t kws-trainer:local .

train: trainer
	mkdir -p artifacts data
	set -o pipefail; docker run --rm --shm-size=1g -v "$(DATA):/data" -v "$(CURDIR)/artifacts:/artifacts" \
	  kws-trainer:local --classes yes no up down --epochs $(EPOCHS) --seed 42 --out /artifacts \
	  2>&1 | tee artifacts/train.log

runtime:
	docker build --target runtime --build-arg GIT_COMMIT=$(GIT_COMMIT) -t kws-api:local .

run: stop
	docker run -d --name kws -p 8000:8000 kws-api:local
	for i in $$(seq 1 30); do curl -sf http://127.0.0.1:8000/health && exit 0; sleep 2; done; exit 1

stop:
	docker rm -f kws 2>/dev/null || true

verify:
	python scripts/verify_model.py --url http://127.0.0.1:8000 --expected samples/expected.json \
	  --out metrics/verify.json

bench:
	python scripts/benchmark.py --url http://127.0.0.1:8000 --n 100 --warmup 10 --out metrics/latency.json

report:
	python scripts/make_report.py --metrics metrics/ --model-metrics artifacts/metrics.json \
	  --min-accuracy 90 --out metrics/report.md

test:
	API_URL=http://127.0.0.1:8000 pytest tests/ -v --junitxml=test-results/junit.xml

all: lint train runtime run verify bench report test

clean: stop
	rm -rf metrics test-results
