from pathlib import Path

from fastapi.testclient import TestClient

from src.common.settings import Settings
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
    assert not hanging_news_api.is_started
