import json
import logging
from collections.abc import AsyncIterator, Callable, Iterator
from datetime import UTC, datetime
from io import StringIO
from itertools import count
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import aiosqlite
import pytest
import structlog

from src.common import logger as logger_module
from src.common.database import open_database
from src.models.article import Article, Topic

ArticleFactory = Callable[..., Article]
LogReader = Callable[[], list[dict[str, Any]]]


@pytest.fixture(autouse=True)
def restore_logging() -> Iterator[None]:
    root_logger = logging.getLogger()
    original_handlers, original_level = root_logger.handlers[:], root_logger.level
    yield
    root_logger.handlers[:] = original_handlers
    root_logger.setLevel(original_level)
    structlog.contextvars.clear_contextvars()
    structlog.reset_defaults()


@pytest.fixture
def read_logs(monkeypatch: pytest.MonkeyPatch) -> LogReader:
    """Return the JSON log lines written since the last call.

    Logs go to a private stream, because pytest replaces sys.stderr between setup and the test.
    """
    log_stream = StringIO()
    monkeypatch.setattr(logger_module, "sys", SimpleNamespace(stderr=log_stream))

    def read_new_entries() -> list[dict[str, Any]]:
        lines = log_stream.getvalue().splitlines()
        log_stream.seek(0)
        log_stream.truncate()
        return [json.loads(line) for line in lines]

    return read_new_entries


@pytest.fixture
def database_path(tmp_path: Path) -> Path:
    return tmp_path / "nested" / "news.db"


@pytest.fixture
async def db(database_path: Path) -> AsyncIterator[aiosqlite.Connection]:
    connection = await open_database(database_path)
    yield connection
    await connection.close()


@pytest.fixture
def make_article() -> ArticleFactory:
    article_numbers = count(1)

    def build_article(**overrides: Any) -> Article:  # noqa: ANN401
        number = next(article_numbers)
        fields: dict[str, Any] = {
            "id": f"article-{number}",
            "url": f"https://example.com/{number}",
            "title": f"Drone headline {number}",
            "source_name": "Example News",
            "description": None,
            "content_snippet": None,
            "author": None,
            "image_url": None,
            "published_at": datetime(2026, 12, 1, 12, tzinfo=UTC),
            "created_at": datetime(2026, 12, 2, 12, tzinfo=UTC),
            "is_drone_news": True,
            "topic": Topic.OTHER,
        }
        return Article(**(fields | overrides))

    return build_article
