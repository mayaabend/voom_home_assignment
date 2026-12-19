import asyncio
import logging
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from src.clients import news_api
from src.clients.news_api import NewsApiArticle
from src.common.database import open_database
from src.common.settings import Settings
from src.main import create_app
from src.models.article import Article
from src.models.fetch_run import FetchRun
from src.repositories.article_repository import insert_new_articles
from src.repositories.fetch_run_repository import insert_fetch_run
from tests.conftest import LogReader

# The test client's own request messages would mix with the app's logs.
logging.getLogger("httpx2").setLevel(logging.WARNING)

Seeder = Callable[..., None]
ClientStarter = Callable[[], AbstractContextManager[TestClient]]


class HangingNewsApi:
    """Never answers, so tests control what is stored and can observe cancellation."""

    def __init__(self) -> None:
        self.is_started = False
        self.is_cancelled = False

    async def fetch(self, *_: object) -> list[NewsApiArticle]:
        self.is_started = True
        try:
            await asyncio.Event().wait()
        except asyncio.CancelledError:
            self.is_cancelled = True
            raise
        return []


@pytest.fixture(autouse=True)
def hanging_news_api(monkeypatch: pytest.MonkeyPatch) -> HangingNewsApi:
    fake_news_api = HangingNewsApi()
    monkeypatch.setattr(news_api, "fetch_latest_articles", fake_news_api.fetch)
    return fake_news_api


@pytest.fixture
def app_settings(database_path: Path, tmp_path: Path) -> Settings:
    return Settings(
        _env_file=None,  # pyright: ignore[reportCallIssue]
        news_api_key="secret-key",
        # Set here so a key in the developer's environment is never used.
        anthropic_api_key=None,
        database_path=database_path,
        web_dist_path=tmp_path / "not-built",
    )


@pytest.fixture
def seed(database_path: Path) -> Seeder:
    """Fill the database before the app starts."""

    async def store(articles: list[Article], runs: list[FetchRun]) -> None:
        connection = await open_database(database_path)
        await insert_new_articles(articles, connection)
        for run in runs:
            await insert_fetch_run(run, connection)
        await connection.close()

    def run_store(
        articles: list[Article] | None = None, runs: list[FetchRun] | None = None
    ) -> None:
        asyncio.run(store(articles or [], runs or []))

    return run_store


@pytest.fixture
def start_client(app_settings: Settings, read_logs: LogReader) -> ClientStarter:
    # Requesting read_logs starts log capture before the app sets up its log output.
    return lambda: TestClient(create_app(app_settings))


@pytest.fixture
def client(start_client: ClientStarter) -> Iterator[TestClient]:
    with start_client() as test_client:
        yield test_client
