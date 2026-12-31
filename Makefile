.PHONY: sync lint test test-props bench-fake bench-smoke bench bench-report \
	docs docs-serve \
	demo-api demo-image demo-smoke demo-openapi demo-answers demo-examples demo-web demo-web-check

sync:
	uv sync --all-extras --group bench --group demo

lint:
	uv run ruff check .
	uv run ruff format --check .
	uv run pyright
	uv run --group demo pyright demo/api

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

# The documentation website, built into site/. A broken link stops it.
docs:
	uv run mkdocs build --strict

# The same at http://localhost:8000, built again after every change.
docs-serve:
	uv run mkdocs serve

demo-api:
	uv run --group demo uvicorn demo.api.main:app --reload --port 8000 --no-access-log --no-proxy-headers

# The demo API as a Docker image, then started on port 8000 without any key.
demo-image:
	docker build -f demo/api/Dockerfile -t contextanvil-demo .
	docker run --rm -p 8000:8000 contextanvil-demo

# Checks a running demo API from outside; spends no money.
demo-smoke:
	uv run python -m demo.api.smoke http://localhost:8000

# The API's description, from which the frontend's types are made.
demo-openapi:
	uv run --group demo python -m demo.api.export_openapi

# The stored answers. HUMAN RUNS THIS: it calls a real model (about 2 cents) and asks first.
# Free placeholders: ARGS=--fake-llm
demo-answers:
	uv run --group demo --group bench python -m demo.api.precompute $(ARGS)

# What the website shows without a server. Free; loads the reranker. Only compare: ARGS=--check
demo-examples:
	uv run --group demo python -m demo.api.export_examples $(ARGS)

# First time: cd demo/web && npm ci
demo-web:
	cd demo/web && npm run dev

# Everything CI checks for the website. Starts the demo API if none is running.
demo-web-check:
	cd demo/web && npm run lint && npm run typecheck && npm test && npm run build && npm run build:server && npm run e2e
