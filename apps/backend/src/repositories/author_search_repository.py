import json

import aiosqlite

from src.common.database import to_database_time, transaction
from src.models.author import AuthorSearch, WebProfile


async def insert_author_search(search: AuthorSearch, db: aiosqlite.Connection) -> None:
    async with transaction(db):
        await db.execute(
            "INSERT INTO author_searches "
            "(author_name, publisher, summary, source_urls, searched_at) VALUES (?, ?, ?, ?, ?) "
            "ON CONFLICT (author_name, publisher) DO NOTHING",
            (
                search.author_name,
                search.publisher,
                search.profile.summary if search.profile else None,
                json.dumps(search.profile.source_urls if search.profile else []),
                to_database_time(search.searched_at),
            ),
        )


async def get_author_search(
    author_name: str, publisher: str, db: aiosqlite.Connection
) -> AuthorSearch | None:
    cursor = await db.execute(
        "SELECT author_name, publisher, summary, source_urls, searched_at FROM author_searches "
        "WHERE author_name = ? AND publisher = ?",
        (author_name, publisher),
    )
    row = await cursor.fetchone()
    if row is None:
        return None
    profile = (
        None
        if row["summary"] is None
        else WebProfile(summary=row["summary"], source_urls=json.loads(row["source_urls"]))
    )
    return AuthorSearch(
        author_name=row["author_name"],
        publisher=row["publisher"],
        profile=profile,
        searched_at=row["searched_at"],
    )
