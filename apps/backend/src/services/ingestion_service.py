from asyncio import sleep
from datetime import UTC, datetime
from time import perf_counter
from urllib.parse import urlsplit
from uuid import uuid4

import aiosqlite
import httpx
from anthropic import AsyncAnthropic
from structlog.contextvars import bound_contextvars

from src.clients import news_api
from src.clients.news_api import NewsApiArticle
from src.common.errors import AppError, NewsApiError
from src.common.logger import get_logger
from src.common.settings import Settings
from src.common.timing import elapsed_ms
from src.models.article import Article
from src.models.fetch_run import FetchRun
from src.repositories import article_repository, fetch_run_repository
from src.services import classification_service
from src.services.language_service import ENGLISH, is_english
from src.services.topic_service import label_by_rules

# News API replaces the title of articles that publishers withdrew.
REMOVED_TITLE = "[Removed]"
UNKNOWN_SOURCE_NAME = "Unknown source"
UNEXPECTED_ERROR_CODE = "unexpected_error"

logger = get_logger(__name__)


async def run_fetch_loop(
    settings: Settings,
    http: httpx.AsyncClient,
    anthropic_client: AsyncAnthropic | None,
    db: aiosqlite.Connection,
) -> None:
    """Fetch now or when due, then once per interval, until cancelled."""
    interval_minutes = settings.fetch_interval_minutes
    latest_success = await fetch_run_repository.get_latest_successful_run(db)
    last_success_at = latest_success.finished_at if latest_success else None
    if seconds_until_due(last_success_at, datetime.now(UTC), interval_minutes) > 0:
        # Covers articles stored before a key was added or while Claude was down. A fetch that is
        # already due goes first, because classifying can take minutes and runs after it anyway.
        await _classify_articles(anthropic_client, db)
    await sleep(seconds_until_due(last_success_at, datetime.now(UTC), interval_minutes))
    while True:
        try:
            await run_fetch(settings, http, db)
        except Exception as error:
            # One bad run must not stop collection for as long as the server stays up.
            logger.exception("ingestion.run_not_recorded", error_type=type(error).__name__)
        await _classify_articles(anthropic_client, db)
        await sleep(interval_minutes * 60)


async def run_fetch(
    settings: Settings, http: httpx.AsyncClient, db: aiosqlite.Connection
) -> FetchRun:
    fetch_id = str(uuid4())
    started_at = perf_counter()
    new_article_count = 0
    error_code: str | None = None
    with bound_contextvars(fetch_id=fetch_id):
        try:
            received_articles = await _fetch_articles(settings, http)
            new_article_count = await _store_articles(received_articles, settings.news_language, db)
            logger.info(
                "ingestion.fetch_completed",
                received_count=len(received_articles),
                new_article_count=new_article_count,
                duration_ms=elapsed_ms(started_at),
            )
        except Exception as error:
            is_expected = isinstance(error, AppError)
            error_code = error.code if isinstance(error, AppError) else UNEXPECTED_ERROR_CODE
            logger.error(
                "ingestion.fetch_failed",
                error_code=error_code,
                error_type=type(error).__name__,
                duration_ms=elapsed_ms(started_at),
                exc_info=not is_expected,
            )
        run = FetchRun(
            id=fetch_id,
            finished_at=datetime.now(UTC),
            is_successful=error_code is None,
            new_article_count=new_article_count,
            error_code=error_code,
        )
        await fetch_run_repository.insert_fetch_run(run, db)
    return run


def seconds_until_due(
    last_success_at: datetime | None, now: datetime, interval_minutes: int
) -> float:
    if last_success_at is None:
        return 0
    interval_seconds = interval_minutes * 60
    remaining_seconds = interval_seconds - (now - last_success_at).total_seconds()
    # The upper bound covers a system clock that was moved backwards.
    return min(max(remaining_seconds, 0), interval_seconds)


async def _classify_articles(
    anthropic_client: AsyncAnthropic | None, db: aiosqlite.Connection
) -> None:
    if anthropic_client is None:
        return
    try:
        await classification_service.classify_waiting_articles(anthropic_client, db)
    except Exception as error:
        # Articles keep their rule labels, and collecting news matters more than better labels.
        logger.exception("classification.pass_failed", error_type=type(error).__name__)


async def _fetch_articles(settings: Settings, http: httpx.AsyncClient) -> list[NewsApiArticle]:
    if settings.news_api_key is None:
        raise NewsApiError("news_api_key_missing")
    return await news_api.fetch_latest_articles(
        settings.news_query, settings.news_language, settings.news_api_key, http
    )


async def _store_articles(
    received_articles: list[NewsApiArticle], language: str, db: aiosqlite.Connection
) -> int:
    created_at = datetime.now(UTC)
    articles = [
        article
        for received_article in received_articles
        if (article := _build_article(received_article, language, created_at)) is not None
    ]
    return await article_repository.insert_new_articles(articles, db)


def _build_article(received: NewsApiArticle, language: str, created_at: datetime) -> Article | None:
    title = (received.title or "").strip()
    if not title or title == REMOVED_TITLE:
        reason = "removed" if title else "missing_title"
        logger.warning("ingestion.article_skipped", reason=reason)
        return None
    if received.url is None or not _is_web_url(received.url):
        logger.warning("ingestion.article_skipped", reason="invalid_url")
        return None
    # News API labels some articles in other languages as English.
    if language == ENGLISH and not is_english(title, received.description):
        logger.warning("ingestion.article_skipped", reason="not_english")
        return None
    image_url = received.image_url
    label = label_by_rules(title, received.description)
    return Article(
        id=str(uuid4()),
        url=received.url,
        title=title,
        source_name=(received.source_name or "").strip() or UNKNOWN_SOURCE_NAME,
        description=received.description,
        content_snippet=received.content,
        author=received.author,
        image_url=image_url if image_url and _is_web_url(image_url) else None,
        published_at=received.published_at,
        created_at=created_at,
        is_drone_news=label.is_drone_news,
        topic=label.topic,
    )


def _is_web_url(url: str) -> bool:
    """Reject links such as `javascript:`, which would run code when clicked."""
    try:
        parts = urlsplit(url)
    except ValueError:
        return False
    return parts.scheme in ("http", "https") and bool(parts.netloc)
