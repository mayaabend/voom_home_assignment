from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient

from src.models.fetch_run import FetchRun
from tests.routes.conftest import ClientStarter, Seeder

NOON = datetime(2026, 12, 1, 12, tzinfo=UTC)


def build_run(run_id: str, finished_at: datetime, error_code: str | None) -> FetchRun:
    return FetchRun(
        id=run_id,
        finished_at=finished_at,
        is_successful=error_code is None,
        new_article_count=0,
        error_code=error_code,
    )


def test_status_before_first_fetch(client: TestClient) -> None:
    assert client.get("/api/status").json() == {
        "last_success_at": None,
        "is_latest_attempt_failed": False,
        "is_sample_mode": False,
    }


def test_status_after_failure_keeps_last_success(seed: Seeder, start_client: ClientStarter) -> None:
    seed(
        runs=[
            build_run("success", NOON, None),
            build_run("failure", NOON + timedelta(hours=1), "news_api_unavailable"),
        ]
    )
    with start_client() as client:
        assert client.get("/api/status").json() == {
            "last_success_at": "2026-12-01T12:00:00Z",
            "is_latest_attempt_failed": True,
            "is_sample_mode": False,
        }


def test_status_after_recovery_is_not_failed(seed: Seeder, start_client: ClientStarter) -> None:
    seed(
        runs=[
            build_run("failure", NOON, "news_api_unavailable"),
            build_run("success", NOON + timedelta(hours=1), None),
        ]
    )
    with start_client() as client:
        assert client.get("/api/status").json()["is_latest_attempt_failed"] is False
