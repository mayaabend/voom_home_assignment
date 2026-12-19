import asyncio
import sqlite3
import threading
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

import aiosqlite
import pytest

from src.common.database import open_database, to_database_time, transaction

INSERT_RUN = (
    "INSERT INTO fetch_runs (id, finished_at, is_successful, new_article_count) "
    "VALUES (?, '2026-12-01T12:00:00Z', 1, 0)"
)


# The articles table as it was before relevance was stored.
OLD_SCHEMA = """
CREATE TABLE articles (
    row_number INTEGER PRIMARY KEY,
    id TEXT NOT NULL UNIQUE,
    url TEXT NOT NULL UNIQUE,
    title TEXT NOT NULL,
    source_name TEXT NOT NULL,
    description TEXT,
    content_snippet TEXT,
    author TEXT,
    image_url TEXT,
    published_at TEXT NOT NULL,
    created_at TEXT NOT NULL,
    topic TEXT NOT NULL
);
INSERT INTO articles (id, url, title, source_name, published_at, created_at, topic)
VALUES ('old-1', 'https://example.com/old', 'Old drone story', 'Example News',
        '2026-12-01T12:00:00Z', '2026-12-02T12:00:00Z', 'other');
"""


async def count_runs(db: aiosqlite.Connection) -> int:
    cursor = await db.execute("SELECT COUNT(*) FROM fetch_runs")
    row = await cursor.fetchone()
    assert row is not None
    return row[0]


async def test_unusable_file_fails_without_leaving_a_thread(tmp_path: Path) -> None:
    broken_file = tmp_path / "broken.db"
    broken_file.write_bytes(b"this is not a database" * 100)
    threads_before = set(threading.enumerate())
    with pytest.raises(sqlite3.DatabaseError):
        await open_database(broken_file)
    # A connection left open keeps its thread, which stops the process from exiting.
    for thread in set(threading.enumerate()) - threads_before:
        thread.join(timeout=2)
        assert not thread.is_alive()


async def test_old_database_is_upgraded_and_keeps_its_articles(tmp_path: Path) -> None:
    old_file = tmp_path / "old.db"
    with closing(sqlite3.connect(old_file)) as old_connection:
        old_connection.executescript(OLD_SCHEMA)
    for _ in range(2):  # the second start must not try to add the columns again
        connection = await open_database(old_file)
        cursor = await connection.execute(
            "SELECT title, is_drone_news, classified_by, classification_attempts FROM articles"
        )
        rows = [tuple(row) for row in await cursor.fetchall()]
        await connection.close()
        assert rows == [("Old drone story", 1, "rules", 0)]


async def test_transaction_saves_on_success(db: aiosqlite.Connection) -> None:
    async with transaction(db):
        await db.execute(INSERT_RUN, ("first",))
    assert not db.in_transaction
    assert await count_runs(db) == 1


async def test_transaction_saves_nothing_on_failure(db: aiosqlite.Connection) -> None:
    with pytest.raises(sqlite3.IntegrityError):
        async with transaction(db):
            await db.execute(INSERT_RUN, ("same",))
            await db.execute(INSERT_RUN, ("same",))
    assert not db.in_transaction
    assert await count_runs(db) == 0


async def test_failed_transaction_keeps_an_overlapping_write(db: aiosqlite.Connection) -> None:
    has_first_written = asyncio.Event()
    has_second_started = asyncio.Event()

    async def write_successfully() -> None:
        async with transaction(db):
            await db.execute(INSERT_RUN, ("kept",))
            has_first_written.set()
            await has_second_started.wait()
            # Give the second write time to fail while this one is unfinished.
            await asyncio.sleep(0.05)

    async def write_and_fail() -> None:
        await has_first_written.wait()
        has_second_started.set()
        async with transaction(db):
            await db.execute(INSERT_RUN, ("lost",))
            raise ValueError("failed write")

    outcomes = await asyncio.gather(write_successfully(), write_and_fail(), return_exceptions=True)
    assert outcomes[0] is None
    assert isinstance(outcomes[1], ValueError)
    cursor = await db.execute("SELECT id FROM fetch_runs")
    assert [row["id"] for row in await cursor.fetchall()] == ["kept"]


def test_database_time_pads_early_years() -> None:
    assert to_database_time(datetime(900, 1, 2, tzinfo=UTC)) == "0900-01-02T00:00:00Z"
