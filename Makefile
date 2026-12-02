PYTHON ?= .venv/bin/python
SKYPILOT_BENCH_SOURCE ?= nis/skypilot
OUTPUT_DIR ?= nis/evidence

export SKYPILOT_BENCH_SOURCE

.PHONY: demo pilot test

demo:
	@"$(PYTHON)" -m skypilot_bench.run \
		--source "$(SKYPILOT_BENCH_SOURCE)" \
		--input nis/data/capacity-six-jobs.json \
		--output "$(OUTPUT_DIR)/kt2-saved-run.json" --check-oracle

pilot:
	@"$(PYTHON)" -m skypilot_bench.pilot \
		--source "$(SKYPILOT_BENCH_SOURCE)" \
		--output "$(OUTPUT_DIR)/kt2-pilot-raw.json" \
		--artifacts-dir "$(OUTPUT_DIR)/kt2-pilot"
	@"$(PYTHON)" -m skypilot_bench.summarize \
		--input "$(OUTPUT_DIR)/kt2-pilot-raw.json" \
		--output-json "$(OUTPUT_DIR)/kt2-pilot-summary.json" \
		--output-md "$(OUTPUT_DIR)/kt2-pilot-summary.md"

test:
	@"$(PYTHON)" -m unittest discover -s tests -v
	@"$(PYTHON)" -m skypilot_bench.checks.model
	@"$(PYTHON)" -m skypilot_bench.checks.capacity \
		--source "$(SKYPILOT_BENCH_SOURCE)" \
		--output "$(OUTPUT_DIR)/capacity-ilp.json"
