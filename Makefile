.PHONY: install run demo test lint

install:
	uv sync

run:
	uv run uvicorn --app-dir apps/backend --factory src.main:create_app \
		--host 127.0.0.1 --port 8000 --no-access-log

# Invented articles, no News API key, and a separate database file.
demo: export SAMPLE_MODE = true
demo: export DATABASE_PATH = data/sample.db
demo: run

test:
	uv run pytest

lint:
	uv run ruff check
	uv run ruff format --check
	uv run pyright
