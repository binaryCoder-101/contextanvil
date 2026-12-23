.PHONY: sync lint test test-props bench-fake bench-smoke bench bench-report demo-api demo-web

sync:
	uv sync --all-extras --group bench

lint:
	uv run ruff check .
	uv run ruff format --check .
	uv run pyright

test:
	uv run pytest

test-props:
	uv run pytest tests/property --hypothesis-profile=thorough --hypothesis-show-statistics

# Free and offline: the whole harness with the fake model (results in benchmarks/results/_fake).
bench-fake:
	uv run --group bench python -m benchmarks.run --config benchmarks/configs/smoke.yaml --smoke --fake-llm
	uv run --group bench python -m benchmarks.report --results-dir benchmarks/results/_fake

# Calls a real model (costs money; prints an estimate and asks first). Extra flags: ARGS=--fake-llm
bench-smoke:
	uv run --group bench python -m benchmarks.run --config benchmarks/configs/smoke.yaml --smoke $(ARGS)

# Full benchmarks. HUMAN RUNS THIS.
bench:
	uv run --group bench python -m benchmarks.run --config benchmarks/configs/full.yaml $(ARGS)

# Charts and tables for the latest results.
bench-report:
	uv run --group bench python -m benchmarks.report

demo-api:
	uv run uvicorn demo.api.main:app --reload --port 8000

demo-web:
	cd demo/web && npm run dev
