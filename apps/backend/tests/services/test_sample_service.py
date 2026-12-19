from datetime import UTC, datetime, timedelta

import aiosqlite

from src.common.constants import DEFAULT_PAGE_SIZE
from src.models.article import Topic
from src.repositories.article_repository import list_all_articles, search_articles
from src.services.author_service import parse_person_name
from src.services.sample_service import load_sample_articles

NOW = datetime(2026, 12, 19, 12, tzinfo=UTC)


async def test_samples_cover_every_topic_and_more_than_one_page(db: aiosqlite.Connection) -> None:
    sample_count = await load_sample_articles(NOW, db)
    articles = await list_all_articles(db)
    assert len(articles) == sample_count >= 25 > DEFAULT_PAGE_SIZE
    assert {article.topic for article in articles} == set(Topic)


async def test_every_sample_is_labelled(db: aiosqlite.Connection) -> None:
    await load_sample_articles(NOW, db)
    for article in await list_all_articles(db):
        assert article.title.startswith("[Sample] ")
        assert article.url.startswith("https://example.com/sample/")


async def test_samples_are_recent(db: aiosqlite.Connection) -> None:
    await load_sample_articles(NOW, db)
    for article in await list_all_articles(db):
        assert NOW - timedelta(days=30) < article.published_at < NOW


async def test_samples_show_each_kind_of_author(db: aiosqlite.Connection) -> None:
    await load_sample_articles(NOW, db)
    articles = await list_all_articles(db)
    authors = [article.author for article in articles]
    assert None in authors
    assert any(
        article.author and parse_person_name(article.author, article.source_name) is None
        for article in articles
    )
    assert any(author and authors.count(author) >= 3 for author in authors)


async def test_search_suggested_on_the_page_finds_a_sample(db: aiosqlite.Connection) -> None:
    await load_sample_articles(NOW, db)
    # The search box on the web page suggests these words.
    _, total = await search_articles("FAA rule", None, DEFAULT_PAGE_SIZE, 0, db)
    assert total > 0


async def test_loading_twice_adds_nothing(db: aiosqlite.Connection) -> None:
    await load_sample_articles(NOW, db)
    assert await load_sample_articles(NOW + timedelta(hours=1), db) == 0
