import asyncio
from datetime import UTC, datetime, timedelta
from typing import Any

import aiosqlite
import httpx
import pytest
from anthropic import AsyncAnthropic

from src.clients import news_api
from src.clients.news_api import NewsApiArticle
from src.common.errors import NewsApiError
from src.common.logger import configure_logging
from src.common.settings import Settings
from src.models.article import Article, Topic
from src.models.fetch_run import FetchRun
from src.repositories import fetch_run_repository
from src.repositories.article_repository import list_all_articles
from src.services import classification_service, ingestion_service
from src.services.ingestion_service import run_fetch, run_fetch_loop, seconds_until_due
from tests.conftest import LogReader

NOW = datetime(2026, 12, 19, 12, tzinfo=UTC)


class FakeNewsApi:
    """Returns or raises each queued outcome in turn; the last one repeats."""

    def __init__(self) -> None:
        self.outcomes: list[list[NewsApiArticle] | Exception] = [[]]
        self.call_count = 0

    async def fetch(self, *_: object) -> list[NewsApiArticle]:
        outcome = self.outcomes[min(self.call_count, len(self.outcomes) - 1)]
        self.call_count += 1
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


@pytest.fixture
def news(monkeypatch: pytest.MonkeyPatch) -> FakeNewsApi:
    fake_news_api = FakeNewsApi()
    monkeypatch.setattr(news_api, "fetch_latest_articles", fake_news_api.fetch)
    return fake_news_api


@pytest.fixture
def settings() -> Settings:
    return Settings(_env_file=None, news_api_key="secret-key")  # pyright: ignore


def build_news(**overrides: Any) -> NewsApiArticle:  # noqa: ANN401
    fields: dict[str, Any] = {
        "title": "Drone crash",
        "url": "https://example.com/crash",
        "source_name": "Example News",
        "published_at": NOW,
    }
    return NewsApiArticle(**(fields | overrides))


async def fetch_once(settings: Settings, db: aiosqlite.Connection) -> FetchRun:
    async with httpx.AsyncClient() as http:
        return await run_fetch(settings, http, db)


async def fetch_and_list(
    articles: list[NewsApiArticle],
    news: FakeNewsApi,
    settings: Settings,
    db: aiosqlite.Connection,
) -> list[Article]:
    news.outcomes = [articles]
    await fetch_once(settings, db)
    return await list_all_articles(db)


async def test_new_articles_are_stored_with_topics(
    news: FakeNewsApi, settings: Settings, db: aiosqlite.Connection
) -> None:
    (article,) = await fetch_and_list(
        [build_news(title="  Drone crash  ", content="Snippet", author="Jane")], news, settings, db
    )
    assert (article.title, article.topic) == ("Drone crash", Topic.SAFETY)
    assert (article.content_snippet, article.author) == ("Snippet", "Jane")
    assert article.published_at == NOW


async def test_new_article_without_a_drone_headline_is_stored_hidden(
    news: FakeNewsApi, settings: Settings, db: aiosqlite.Connection
) -> None:
    (article,) = await fetch_and_list([build_news(title="Scene: Saguaro")], news, settings, db)
    assert not article.is_drone_news


@pytest.mark.parametrize(
    "overrides",
    [
        {"title": None},
        {"title": "   "},
        {"title": "[Removed]"},
        {"url": None},
        {"url": "javascript:alert(1)"},
        {"url": "https://"},
        {"url": "https://[broken"},
    ],
)
async def test_unusable_articles_are_skipped(
    overrides: dict[str, str | None],
    news: FakeNewsApi,
    settings: Settings,
    db: aiosqlite.Connection,
) -> None:
    usable = build_news(title="Usable", url="https://example.com/usable")
    stored = await fetch_and_list([build_news(**overrides), usable], news, settings, db)
    assert [article.title for article in stored] == ["Usable"]


ROMANIAN_ARTICLE = {
    "title": "Nicușor Dan afirmă că navele comerciale au fost atacate de drone rusești",
    "description": "Președintele a făcut declarații după un briefing de securitate.",
}


async def test_article_in_another_language_is_skipped(
    news: FakeNewsApi, settings: Settings, db: aiosqlite.Connection, read_logs: LogReader
) -> None:
    configure_logging("INFO")
    assert await fetch_and_list([build_news(**ROMANIAN_ARTICLE)], news, settings, db) == []
    skipped_entry, _ = read_logs()
    assert skipped_entry["reason"] == "not_english"


async def test_language_is_not_checked_when_the_app_is_set_to_another_one(
    news: FakeNewsApi, settings: Settings, db: aiosqlite.Connection
) -> None:
    other_settings = settings.model_copy(update={"news_language": "fr"})
    stored = await fetch_and_list([build_news(**ROMANIAN_ARTICLE)], news, other_settings, db)
    assert len(stored) == 1


async def test_unsafe_image_url_is_dropped_but_article_kept(
    news: FakeNewsApi, settings: Settings, db: aiosqlite.Connection
) -> None:
    (article,) = await fetch_and_list(
        [build_news(image_url="javascript:alert(1)")], news, settings, db
    )
    assert article.image_url is None


@pytest.mark.parametrize("source_name", [None, "", "  "])
async def test_missing_source_name_becomes_unknown_source(
    source_name: str | None, news: FakeNewsApi, settings: Settings, db: aiosqlite.Connection
) -> None:
    (article,) = await fetch_and_list([build_news(source_name=source_name)], news, settings, db)
    assert article.source_name == "Unknown source"


async def test_second_fetch_counts_only_new_articles(
    news: FakeNewsApi, settings: Settings, db: aiosqlite.Connection
) -> None:
    first, second = build_news(), build_news(url="https://example.com/second")
    news.outcomes = [[first], [first, second]]
    assert (await fetch_once(settings, db)).new_article_count == 1
    latest_run = await fetch_once(settings, db)
    assert latest_run.new_article_count == 1
    assert latest_run.is_successful
    assert await fetch_run_repository.get_latest_successful_run(db) is not None


async def test_failed_fetch_is_recorded_and_stored_articles_remain(
    news: FakeNewsApi, settings: Settings, db: aiosqlite.Connection
) -> None:
    news.outcomes = [[build_news()], NewsApiError("news_api_invalid_response")]
    await fetch_once(settings, db)
    failed_run = await fetch_once(settings, db)
    assert not failed_run.is_successful
    assert failed_run.error_code == "news_api_invalid_response"
    latest_run = await fetch_run_repository.get_latest_run(db)
    assert latest_run is not None
    assert latest_run.id == failed_run.id
    assert len(await list_all_articles(db)) == 1


async def test_unexpected_error_is_recorded_as_unexpected_error(
    news: FakeNewsApi, settings: Settings, db: aiosqlite.Connection
) -> None:
    news.outcomes = [RuntimeError("bug")]
    assert (await fetch_once(settings, db)).error_code == "unexpected_error"


async def test_fetch_logs_share_the_fetch_run_id(
    news: FakeNewsApi, settings: Settings, db: aiosqlite.Connection, read_logs: LogReader
) -> None:
    configure_logging("INFO")
    news.outcomes = [[build_news(), build_news(title=None)], NewsApiError("news_api_unavailable")]

    successful_run = await fetch_once(settings, db)
    skipped_entry, completed_entry = read_logs()
    assert skipped_entry["event"] == "ingestion.article_skipped"
    assert skipped_entry["reason"] == "missing_title"
    assert completed_entry["event"] == "ingestion.fetch_completed"
    assert (completed_entry["received_count"], completed_entry["new_article_count"]) == (2, 1)
    assert skipped_entry["fetch_id"] == completed_entry["fetch_id"] == successful_run.id

    failed_run = await fetch_once(settings, db)
    (failed_entry,) = read_logs()
    assert failed_entry["event"] == "ingestion.fetch_failed"
    assert failed_entry["error_code"] == "news_api_unavailable"
    assert failed_entry["fetch_id"] == failed_run.id


@pytest.mark.parametrize(
    ("last_success_at", "expected_seconds"),
    [
        pytest.param(None, 0, id="first_run_is_due_now"),
        pytest.param(NOW - timedelta(minutes=59), 60, id="recent_success_waits_for_remainder"),
        pytest.param(NOW - timedelta(hours=5), 0, id="old_success_is_due_now"),
        pytest.param(NOW + timedelta(days=1), 3600, id="clock_change_waits_one_interval_at_most"),
    ],
)
def test_next_fetch_is_due(last_success_at: datetime | None, expected_seconds: float) -> None:
    assert seconds_until_due(last_success_at, NOW, 60) == expected_seconds


async def run_loop_until_waits(
    wait_count: int,
    settings: Settings,
    db: aiosqlite.Connection,
    monkeypatch: pytest.MonkeyPatch,
    anthropic_client: AsyncAnthropic | None = None,
) -> list[float]:
    """Run the loop without real waiting, and cancel it at the given wait."""
    waits: list[float] = []

    async def record_wait(seconds: float) -> None:
        waits.append(seconds)
        if len(waits) == wait_count:
            raise asyncio.CancelledError

    monkeypatch.setattr(ingestion_service, "sleep", record_wait)
    async with httpx.AsyncClient() as http:
        with pytest.raises(asyncio.CancelledError):
            await run_fetch_loop(settings, http, anthropic_client, db)
    return waits


async def test_loop_continues_after_a_failed_fetch(
    news: FakeNewsApi,
    settings: Settings,
    db: aiosqlite.Connection,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    news.outcomes = [NewsApiError("news_api_unavailable"), [build_news()]]
    waits = await run_loop_until_waits(3, settings, db, monkeypatch)
    assert waits == [0, 3600, 3600]
    assert len(await list_all_articles(db)) == 1


async def test_loop_continues_when_a_run_cannot_be_recorded(
    news: FakeNewsApi,
    settings: Settings,
    db: aiosqlite.Connection,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def fail_to_record(*_: object) -> None:
        raise aiosqlite.OperationalError("disk full")

    monkeypatch.setattr(fetch_run_repository, "insert_fetch_run", fail_to_record)
    await run_loop_until_waits(3, settings, db, monkeypatch)
    assert news.call_count == 2


async def test_restart_soon_after_success_does_not_fetch_again(
    news: FakeNewsApi,
    settings: Settings,
    db: aiosqlite.Connection,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    await fetch_once(settings, db)
    (first_wait,) = await run_loop_until_waits(1, settings, db, monkeypatch)
    assert 3590 < first_wait <= 3600
    assert news.call_count == 1


class FakeClassification:
    def __init__(self, db: aiosqlite.Connection) -> None:
        self.db = db
        self.stored_counts: list[int] = []
        self.error: Exception | None = None

    async def classify(self, *_: object) -> int:
        self.stored_counts.append(len(await list_all_articles(self.db)))
        if self.error is not None:
            raise self.error
        return 0


@pytest.fixture
def classification(db: aiosqlite.Connection, monkeypatch: pytest.MonkeyPatch) -> FakeClassification:
    fake_classification = FakeClassification(db)
    monkeypatch.setattr(
        classification_service, "classify_waiting_articles", fake_classification.classify
    )
    return fake_classification


async def test_overdue_fetch_runs_before_classification(
    classification: FakeClassification,
    news: FakeNewsApi,
    settings: Settings,
    db: aiosqlite.Connection,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    news.outcomes = [[build_news()]]
    client = AsyncAnthropic(api_key="unused")
    await run_loop_until_waits(2, settings, db, monkeypatch, client)
    assert classification.stored_counts == [1]


async def test_waiting_articles_are_classified_at_startup_when_no_fetch_is_due(
    classification: FakeClassification,
    news: FakeNewsApi,
    settings: Settings,
    db: aiosqlite.Connection,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    news.outcomes = [[build_news()]]
    await fetch_once(settings, db)
    client = AsyncAnthropic(api_key="unused")
    await run_loop_until_waits(1, settings, db, monkeypatch, client)
    assert classification.stored_counts == [1]
    assert news.call_count == 1


async def test_loop_without_a_claude_client_never_classifies(
    classification: FakeClassification,
    news: FakeNewsApi,
    settings: Settings,
    db: aiosqlite.Connection,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    await run_loop_until_waits(2, settings, db, monkeypatch)
    assert classification.stored_counts == []


async def test_classification_crash_does_not_stop_the_loop_or_fail_the_fetch(
    classification: FakeClassification,
    news: FakeNewsApi,
    settings: Settings,
    db: aiosqlite.Connection,
    monkeypatch: pytest.MonkeyPatch,
    read_logs: LogReader,
) -> None:
    configure_logging("INFO")
    classification.error = RuntimeError("bug")
    client = AsyncAnthropic(api_key="unused")
    await run_loop_until_waits(3, settings, db, monkeypatch, client)
    assert news.call_count == 2
    latest_run = await fetch_run_repository.get_latest_run(db)
    assert latest_run is not None
    assert latest_run.is_successful
    failures = [entry for entry in read_logs() if entry["event"] == "classification.pass_failed"]
    assert [entry["error_type"] for entry in failures] == ["RuntimeError"] * 2
