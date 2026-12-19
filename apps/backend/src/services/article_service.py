import aiosqlite

from src.models.article import Article, Topic
from src.repositories import article_repository


async def list_articles(
    query: str | None, topic: Topic | None, page: int, page_size: int, db: aiosqlite.Connection
) -> tuple[list[Article], int]:
    """Return one page of matching articles, newest first, and the total number of matches."""
    offset = (page - 1) * page_size
    return await article_repository.search_articles(query, topic, page_size, offset, db)
