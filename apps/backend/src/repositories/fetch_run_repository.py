import aiosqlite

from src.common.database import to_database_time, transaction
from src.models.fetch_run import FetchRun

FETCH_RUN_COLUMNS = "id, finished_at, is_successful, new_article_count, error_code"
NEWEST_FIRST = "ORDER BY finished_at DESC, rowid DESC"


async def insert_fetch_run(run: FetchRun, db: aiosqlite.Connection) -> None:
    async with transaction(db):
        await db.execute(
            f"INSERT INTO fetch_runs ({FETCH_RUN_COLUMNS}) VALUES (?, ?, ?, ?, ?)",
            (
                run.id,
                to_database_time(run.finished_at),
                run.is_successful,
                run.new_article_count,
                run.error_code,
            ),
        )


async def get_latest_run(db: aiosqlite.Connection) -> FetchRun | None:
    cursor = await db.execute(f"SELECT {FETCH_RUN_COLUMNS} FROM fetch_runs {NEWEST_FIRST} LIMIT 1")
    row = await cursor.fetchone()
    return FetchRun.model_validate(dict(row)) if row else None


async def get_latest_successful_run(db: aiosqlite.Connection) -> FetchRun | None:
    cursor = await db.execute(
        f"SELECT {FETCH_RUN_COLUMNS} FROM fetch_runs WHERE is_successful {NEWEST_FIRST} LIMIT 1"
    )
    row = await cursor.fetchone()
    return FetchRun.model_validate(dict(row)) if row else None
