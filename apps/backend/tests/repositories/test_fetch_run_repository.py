from datetime import UTC, datetime, timedelta

import aiosqlite

from src.models.fetch_run import FetchRun
from src.repositories.fetch_run_repository import (
    get_latest_run,
    get_latest_successful_run,
    insert_fetch_run,
)

NOON = datetime(2026, 12, 1, 12, tzinfo=UTC)


def build_run(run_id: str, finished_at: datetime, error_code: str | None = None) -> FetchRun:
    return FetchRun(
        id=run_id,
        finished_at=finished_at,
        is_successful=error_code is None,
        new_article_count=3,
        error_code=error_code,
    )


async def test_no_runs_yet(db: aiosqlite.Connection) -> None:
    assert await get_latest_run(db) is None
    assert await get_latest_successful_run(db) is None


async def test_latest_runs_are_found(db: aiosqlite.Connection) -> None:
    successful_run = build_run("second", NOON + timedelta(hours=1))
    failed_run = build_run("third", NOON + timedelta(hours=2), "news_api_unavailable")
    for run in (failed_run, build_run("first", NOON), successful_run):
        await insert_fetch_run(run, db)
    assert await get_latest_run(db) == failed_run
    assert await get_latest_successful_run(db) == successful_run
