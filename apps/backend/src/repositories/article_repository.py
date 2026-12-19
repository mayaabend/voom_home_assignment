import re

import aiosqlite

from src.common.database import to_database_time, transaction
from src.models.article import Article, ArticleLabel, ClassifiedBy, Topic

ARTICLE_COLUMNS = (
    "id, url, title, source_name, description, content_snippet, author, image_url, "
    "published_at, created_at, is_drone_news, topic, classified_by"
)
# Every query whose articles reach a user needs this filter.
IS_SHOWN = "is_drone_news = 1"
NEWEST_FIRST = "ORDER BY published_at DESC, row_number DESC"


async def insert_new_articles(articles: list[Article], db: aiosqlite.Connection) -> int:
    async with transaction(db):
        cursor = await db.executemany(
            f"INSERT INTO articles ({ARTICLE_COLUMNS}) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
            "ON CONFLICT (url) DO NOTHING",
            [
                (
                    article.id,
                    article.url,
                    article.title,
                    article.source_name,
                    article.description,
                    article.content_snippet,
                    article.author,
                    article.image_url,
                    to_database_time(article.published_at),
                    to_database_time(article.created_at),
                    article.is_drone_news,
                    article.topic.value,
                    article.classified_by.value,
                )
                for article in articles
            ],
        )
    return max(cursor.rowcount, 0)


async def search_articles(
    query: str | None, topic: Topic | None, limit: int, offset: int, db: aiosqlite.Connection
) -> tuple[list[Article], int]:
    conditions = [IS_SHOWN]
    parameters: list[str] = []
    search_expression = _build_search_expression(query or "")
    if search_expression:
        conditions.append(
            "row_number IN (SELECT rowid FROM articles_fts WHERE articles_fts MATCH ?)"
        )
        parameters.append(search_expression)
    if topic is not None:
        conditions.append("topic = ?")
        parameters.append(topic.value)
    where_clause = f"WHERE {' AND '.join(conditions)}"

    count_cursor = await db.execute(f"SELECT COUNT(*) FROM articles {where_clause}", parameters)
    count_row = await count_cursor.fetchone()
    page_cursor = await db.execute(
        f"SELECT {ARTICLE_COLUMNS} FROM articles {where_clause} {NEWEST_FIRST} LIMIT ? OFFSET ?",
        [*parameters, limit, offset],
    )
    articles = [_to_article(row) for row in await page_cursor.fetchall()]
    return articles, count_row[0] if count_row else 0


async def get_article(article_id: str, db: aiosqlite.Connection) -> Article | None:
    cursor = await db.execute(
        f"SELECT {ARTICLE_COLUMNS} FROM articles WHERE id = ? AND {IS_SHOWN}", (article_id,)
    )
    row = await cursor.fetchone()
    return _to_article(row) if row else None


async def list_by_author(
    author: str, excluded_id: str, limit: int, db: aiosqlite.Connection
) -> list[Article]:
    cursor = await db.execute(
        f"SELECT {ARTICLE_COLUMNS} FROM articles WHERE author = ? AND id != ? "
        f"AND {IS_SHOWN} {NEWEST_FIRST} LIMIT ?",
        (author, excluded_id, limit),
    )
    return [_to_article(row) for row in await cursor.fetchall()]


async def count_by_author(author: str, db: aiosqlite.Connection) -> int:
    cursor = await db.execute(
        f"SELECT COUNT(*) FROM articles WHERE author = ? AND {IS_SHOWN}", (author,)
    )
    row = await cursor.fetchone()
    return row[0] if row else 0


async def list_all_articles(db: aiosqlite.Connection) -> list[Article]:
    """Include hidden articles."""
    cursor = await db.execute(f"SELECT {ARTICLE_COLUMNS} FROM articles")
    return [_to_article(row) for row in await cursor.fetchall()]


async def list_waiting_articles(
    max_attempts: int, limit: int, db: aiosqlite.Connection
) -> list[Article]:
    """Return articles Claude has not judged, newest first, including those the rules hid."""
    cursor = await db.execute(
        f"SELECT {ARTICLE_COLUMNS} FROM articles "
        f"WHERE classified_by = ? AND classification_attempts < ? {NEWEST_FIRST} LIMIT ?",
        (ClassifiedBy.RULES.value, max_attempts, limit),
    )
    return [_to_article(row) for row in await cursor.fetchall()]


async def save_claude_labels(
    labels_by_id: dict[str, ArticleLabel], unanswered_ids: list[str], db: aiosqlite.Connection
) -> None:
    async with transaction(db):
        await db.executemany(
            "UPDATE articles SET is_drone_news = ?, topic = ?, classified_by = ? WHERE id = ?",
            [
                (label.is_drone_news, label.topic.value, ClassifiedBy.CLAUDE.value, article_id)
                for article_id, label in labels_by_id.items()
            ],
        )
        await db.executemany(
            "UPDATE articles SET classification_attempts = classification_attempts + 1 "
            "WHERE id = ?",
            [(article_id,) for article_id in unanswered_ids],
        )


async def update_rule_labels(
    labels_by_id: dict[str, ArticleLabel], db: aiosqlite.Connection
) -> None:
    async with transaction(db):
        await db.executemany(
            "UPDATE articles SET is_drone_news = ?, topic = ? WHERE id = ? AND classified_by = ?",
            [
                (label.is_drone_news, label.topic.value, article_id, ClassifiedBy.RULES.value)
                for article_id, label in labels_by_id.items()
            ],
        )


def _build_search_expression(text: str) -> str:
    """Quote each word so FTS5 reads it as text, never as search syntax."""
    return " ".join(f'"{word}"' for word in re.findall(r"[^\W_]+", text))


def _to_article(row: aiosqlite.Row) -> Article:
    return Article.model_validate(dict(row))
