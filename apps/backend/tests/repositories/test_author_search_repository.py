from datetime import UTC, datetime
from pathlib import Path

import aiosqlite
import pytest

from src.common.database import open_database
from src.models.author import AuthorSearch, WebProfile
from src.repositories.author_search_repository import get_author_search, insert_author_search

PROFILE = WebProfile(
    summary="Jane Smith covers aviation.", source_urls=["https://example.com/jane"]
)


def build_search(profile: WebProfile | None) -> AuthorSearch:
    return AuthorSearch(
        author_name="Jane Smith",
        publisher="Example News",
        profile=profile,
        searched_at=datetime(2026, 12, 1, 12, tzinfo=UTC),
    )


@pytest.mark.parametrize("profile", [PROFILE, None])
async def test_result_is_kept_across_restarts(
    profile: WebProfile | None, database_path: Path
) -> None:
    connection = await open_database(database_path)
    await insert_author_search(build_search(profile), connection)
    await connection.close()
    connection = await open_database(database_path)
    saved_search = await get_author_search("Jane Smith", "Example News", connection)
    await connection.close()
    assert saved_search == build_search(profile)


async def test_same_name_at_another_publisher_is_a_different_author(
    db: aiosqlite.Connection,
) -> None:
    await insert_author_search(build_search(PROFILE), db)
    assert await get_author_search("Jane Smith", "Other News", db) is None


async def test_second_result_for_the_same_author_keeps_the_first(db: aiosqlite.Connection) -> None:
    await insert_author_search(build_search(PROFILE), db)
    await insert_author_search(build_search(None), db)
    assert await get_author_search("Jane Smith", "Example News", db) == build_search(PROFILE)
