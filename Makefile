.PHONY: sync lint test test-props bench-smoke bench demo-api demo-web

sync:
	uv sync --all-extras

lint:
	uv run ruff check .
	uv run ruff format --check .
	uv run pyright

test:
	uv run pytest

test-props:
	# Exit code 5 = no tests collected (none until Milestone 2).
	uv run pytest tests/property || [ $$? -eq 5 ]

# Calls LLMs unless --fake-llm is used. ASK BEFORE RUNNING with a real backend.
bench-smoke:
	uv run python -m benchmarks.run --config benchmarks/configs/smoke.yaml --smoke

# Full benchmarks. HUMAN RUNS THIS.
bench:
	uv run python -m benchmarks.run --config benchmarks/configs/full.yaml

demo-api:
	uv run uvicorn demo.api.main:app --reload --port 8000

demo-web:
	cd demo/web && npm run dev
