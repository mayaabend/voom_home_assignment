import aiosqlite

from src.models.status import CollectionStatus
from src.repositories import fetch_run_repository


async def get_collection_status(is_sample_mode: bool, db: aiosqlite.Connection) -> CollectionStatus:
    latest_run = await fetch_run_repository.get_latest_run(db)
    latest_success = await fetch_run_repository.get_latest_successful_run(db)
    return CollectionStatus(
        last_success_at=latest_success.finished_at if latest_success else None,
        is_latest_attempt_failed=latest_run is not None and not latest_run.is_successful,
        is_sample_mode=is_sample_mode,
    )
