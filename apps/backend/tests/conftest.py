from collections.abc import AsyncIterator, Callable
from datetime import UTC, datetime
from itertools import count
from pathlib import Path
from typing import Any

import aiosqlite
import pytest

from src.common.database import open_database
from src.models.article import Article, Topic

ArticleFactory = Callable[..., Article]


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
            "title": f"Headline {number}",
            "source_name": "Example News",
            "description": None,
            "content_snippet": None,
            "author": None,
            "image_url": None,
            "published_at": datetime(2026, 12, 1, 12, tzinfo=UTC),
            "created_at": datetime(2026, 12, 2, 12, tzinfo=UTC),
            "topic": Topic.OTHER,
        }
        return Article(**(fields | overrides))

    return build_article
