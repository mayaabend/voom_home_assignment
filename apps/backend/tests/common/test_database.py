import sqlite3
import threading
from datetime import UTC, datetime
from pathlib import Path

import aiosqlite
import pytest

from src.common.database import open_database, to_database_time, transaction

INSERT_RUN = (
    "INSERT INTO fetch_runs (id, finished_at, is_successful, new_article_count) "
    "VALUES (?, '2026-12-01T12:00:00Z', 1, 0)"
)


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


def test_database_time_pads_early_years() -> None:
    assert to_database_time(datetime(900, 1, 2, tzinfo=UTC)) == "0900-01-02T00:00:00Z"
