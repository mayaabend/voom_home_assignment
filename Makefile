.PHONY: install build-web run demo test test-backend test-web lint lint-backend lint-web api-types evaluate evaluate-authors

install:
	uv sync
	npm ci --prefix apps/web

build-web:
	npm run build --prefix apps/web

run: build-web
	uv run uvicorn --app-dir apps/backend --factory src.main:create_app \
		--host 127.0.0.1 --port 8000 --no-access-log

# Invented articles, no News API key, and a separate database file.
demo: export SAMPLE_MODE = true
demo: export DATABASE_PATH = data/sample.db
demo: run

test: test-backend test-web

test-backend:
	uv run pytest

test-web:
	npm test --prefix apps/web

lint: lint-backend lint-web

lint-backend:
	uv run ruff check
	uv run ruff format --check
	uv run pyright

lint-web:
	npm run lint --prefix apps/web

# Run after changing an API response, and commit the result.
api-types:
	uv run python apps/backend/scripts/export_openapi.py > apps/web/openapi.json
	npm run api-types --prefix apps/web
	rm apps/web/openapi.json

# Compares the word rules with Claude on hand-labelled articles. Costs money on every run.
GROUP ?= test
evaluate:
	PYTHONPATH=apps/backend uv run python -m evaluation.evaluate_classifier $(GROUP)

# Compares Claude Opus and Sonnet on the author search. Costs about $2.60 on every run.
evaluate-authors:
	PYTHONPATH=apps/backend uv run python -m evaluation.evaluate_author_search
