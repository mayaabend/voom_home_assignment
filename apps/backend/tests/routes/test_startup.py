import asyncio
import json
import threading
from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import SecretStr

from src.clients import claude
from src.common.database import open_database
from src.common.settings import Settings, get_settings
from src.main import create_app
from src.models.article import Topic
from src.models.fetch_run import FetchRun
from src.repositories.article_repository import list_waiting_articles
from src.services.sample_service import SAMPLE_FILE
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
    assert "app.started" in events
    assert events[-1] == "app.stopped"


def test_shutdown_cancels_a_running_classification(
    app_settings: Settings,
    seed: Seeder,
    make_article: ArticleFactory,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    is_classifying = threading.Event()

    async def hang(*_: object) -> None:
        is_classifying.set()
        await asyncio.Event().wait()

    async def count_waiting() -> int:
        connection = await open_database(app_settings.database_path)
        waiting_articles = await list_waiting_articles(3, 10, connection)
        await connection.close()
        return len(waiting_articles)

    monkeypatch.setattr(claude, "classify_articles", hang)
    recent_run = FetchRun(
        id="run-1",
        finished_at=datetime.now(UTC),
        is_successful=True,
        new_article_count=1,
        error_code=None,
    )
    seed([make_article()], [recent_run])
    settings = app_settings.model_copy(update={"anthropic_api_key": SecretStr("claude-key")})
    with TestClient(create_app(settings)):
        assert is_classifying.wait(timeout=2)
    assert asyncio.run(count_waiting()) == 1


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


def test_sample_mode_shows_every_sample(database_path: Path) -> None:
    settings = Settings(_env_file=None, sample_mode=True, database_path=database_path)  # pyright: ignore
    sample_count = len(json.loads(SAMPLE_FILE.read_text("utf-8")))
    with TestClient(create_app(settings)) as client:
        assert client.get("/api/articles").json()["total"] == sample_count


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


def build_web_page(settings: Settings) -> None:
    settings.web_dist_path.mkdir()
    (settings.web_dist_path / "index.html").write_text("<title>Drone news</title>")


def test_built_page_is_served_at_root(app_settings: Settings, start_client: ClientStarter) -> None:
    build_web_page(app_settings)
    with start_client() as client:
        response = client.get("/")
    assert response.status_code == 200
    assert "<title>Drone news</title>" in response.text


def test_api_errors_stay_json_when_page_is_served(
    app_settings: Settings, start_client: ClientStarter
) -> None:
    build_web_page(app_settings)
    with start_client() as client:
        assert client.get("/api/articles").status_code == 200
        for path in ("/api/missing", "/missing.js"):
            response = client.get(path)
            assert response.status_code == 404
            assert response.json()["error"]["code"] == "not_found"


def test_api_still_works_when_page_is_not_built(
    start_client: ClientStarter, read_logs: LogReader
) -> None:
    with start_client() as client:
        assert client.get("/api/status").status_code == 200
        assert client.get("/").status_code == 404
    assert "web.build_missing" in [entry["event"] for entry in read_logs()]


def test_claude_is_off_without_a_key(client: TestClient) -> None:
    assert get_started_app(client).state.anthropic_client is None


@pytest.mark.parametrize(("is_sample_mode", "is_enabled"), [(False, True), (True, False)])
def test_claude_needs_a_key_and_real_authors(
    is_sample_mode: bool, is_enabled: bool, app_settings: Settings
) -> None:
    settings = app_settings.model_copy(
        update={"anthropic_api_key": SecretStr("claude-key"), "sample_mode": is_sample_mode}
    )
    with TestClient(create_app(settings)) as client:
        assert (get_started_app(client).state.anthropic_client is not None) is is_enabled


def get_started_app(client: TestClient) -> FastAPI:
    assert isinstance(client.app, FastAPI)
    return client.app
