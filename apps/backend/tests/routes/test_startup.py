from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from src.common.settings import Settings, get_settings
from src.main import create_app
from src.models.article import Topic
from tests.conftest import ArticleFactory, LogReader
from tests.routes.conftest import ClientStarter, HangingNewsApi, Seeder


def test_api_responds_while_first_fetch_is_running(
    client: TestClient, hanging_news_api: HangingNewsApi
) -> None:
    assert client.get("/api/articles").status_code == 200
    assert hanging_news_api.is_started


def test_shutdown_cancels_a_running_fetch(
    start_client: ClientStarter, hanging_news_api: HangingNewsApi, read_logs: LogReader
) -> None:
    with start_client() as client:
        client.get("/api/status")
    assert hanging_news_api.is_cancelled
    events = [entry["event"] for entry in read_logs()]
    assert (events[0], events[-1]) == ("app.started", "app.stopped")


def test_topics_are_recalculated_on_startup(
    seed: Seeder, start_client: ClientStarter, make_article: ArticleFactory
) -> None:
    seed([make_article(title="Drone crash", topic=Topic.OTHER)])
    with start_client() as client:
        (item,) = client.get("/api/articles").json()["items"]
    assert item["topic"] == "safety"


def test_sample_mode_never_fetches(database_path: Path, hanging_news_api: HangingNewsApi) -> None:
    settings = Settings(_env_file=None, sample_mode=True, database_path=database_path)  # pyright: ignore
    with TestClient(create_app(settings)) as client:
        assert client.get("/api/status").json()["is_sample_mode"] is True
        assert client.get("/api/articles").json()["total"] >= 25
    assert not hanging_news_api.is_started


def test_invalid_settings_stop_with_only_a_short_message(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.chdir(tmp_path)  # away from the developer's .env file
    monkeypatch.delenv("NEWS_API_KEY", raising=False)
    monkeypatch.delenv("SAMPLE_MODE", raising=False)
    monkeypatch.setenv("FETCH_INTERVAL_MINUTES", "1")
    get_settings.cache_clear()
    with pytest.raises(SystemExit) as stopped:
        create_app()
    assert str(stopped.value) == (
        "Invalid configuration:\n"
        "- FETCH_INTERVAL_MINUTES: Input should be greater than or equal to 15"
    )
    monkeypatch.delenv("FETCH_INTERVAL_MINUTES")
    with pytest.raises(SystemExit, match="- NEWS_API_KEY is required unless SAMPLE_MODE is true"):
        create_app()
