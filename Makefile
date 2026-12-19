.PHONY: install run test lint

install:
	uv sync

run:
	uv run uvicorn --app-dir apps/backend --factory src.main:create_app \
		--host 127.0.0.1 --port 8000 --no-access-log

test:
	uv run pytest

lint:
	uv run ruff check
	uv run ruff format --check
	uv run pyright
