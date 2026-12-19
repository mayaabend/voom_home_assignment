from datetime import UTC, datetime
from time import perf_counter
from typing import Any

import httpx
from pydantic import (
    AliasPath,
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    SecretStr,
    ValidationError,
    field_validator,
)

from src.common.constants import EXCLUDED_NEWS_DOMAINS
from src.common.errors import NewsApiError
from src.common.logger import get_logger
from src.common.timing import elapsed_ms

NEWS_API_URL = "https://newsapi.org/v2/everything"
MAX_ARTICLES_PER_REQUEST = 100
TIMEOUT_SECONDS = 15

logger = get_logger(__name__)


class NewsApiArticle(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True, populate_by_name=True)

    title: str | None = None
    url: str | None = None
    description: str | None = None
    content: str | None = None
    author: str | None = None
    image_url: str | None = Field(default=None, validation_alias="urlToImage")
    source_name: str | None = Field(default=None, validation_alias=AliasPath("source", "name"))
    published_at: AwareDatetime = Field(validation_alias="publishedAt")

    @field_validator("title", "url", "description", "content", "author", "image_url", "source_name")
    @classmethod
    def drop_broken_characters(cls, text: str | None) -> str | None:
        # Text cut in the middle of an emoji leaves half a character, which cannot be stored.
        return text.encode("utf-8", errors="ignore").decode("utf-8") if text else text

    @field_validator("published_at")
    @classmethod
    def convert_to_utc(cls, published_at: datetime) -> datetime:
        try:
            return published_at.astimezone(UTC)
        except OverflowError as error:
            raise ValueError("date is outside the supported range") from error


async def fetch_latest_articles(
    query: str, language: str, api_key: SecretStr, http: httpx.AsyncClient
) -> list[NewsApiArticle]:
    started_at = perf_counter()
    try:
        response = await _send_request(query, language, api_key, http)
        raw_articles = _read_raw_articles(response)
    except NewsApiError as error:
        logger.warning(
            "news_api.request_failed", error_code=error.code, duration_ms=elapsed_ms(started_at)
        )
        raise
    logger.info(
        "news_api.request_completed",
        status_code=response.status_code,
        duration_ms=elapsed_ms(started_at),
    )
    return _parse_articles(raw_articles)


async def _send_request(
    query: str, language: str, api_key: SecretStr, http: httpx.AsyncClient
) -> httpx.Response:
    try:
        response = await http.get(
            NEWS_API_URL,
            params={
                "q": query,
                "language": language,
                "searchIn": "title,description",
                "sortBy": "publishedAt",
                "pageSize": MAX_ARTICLES_PER_REQUEST,
                "excludeDomains": ",".join(EXCLUDED_NEWS_DOMAINS),
            },
            # A header keeps the key out of URLs, which often end up in logs.
            headers={"X-Api-Key": api_key.get_secret_value()},
            timeout=TIMEOUT_SECONDS,
        )
    except httpx.HTTPError as error:
        raise NewsApiError("news_api_unavailable", is_retryable=True) from error

    if response.status_code == httpx.codes.UNAUTHORIZED:
        raise NewsApiError("news_api_unauthorized")
    if response.status_code == httpx.codes.TOO_MANY_REQUESTS:
        raise NewsApiError("news_api_rate_limited", is_retryable=True)
    if response.is_client_error:
        raise NewsApiError("news_api_invalid_request")
    if not response.is_success:
        raise NewsApiError("news_api_unavailable", is_retryable=True)
    return response


def _read_raw_articles(response: httpx.Response) -> list[Any]:
    try:
        body = response.json()
    except ValueError as error:
        raise NewsApiError("news_api_invalid_response", is_retryable=True) from error
    if (
        not isinstance(body, dict)
        or body.get("status") != "ok"
        or not isinstance(body.get("articles"), list)
    ):
        raise NewsApiError("news_api_invalid_response", is_retryable=True)
    return body["articles"]


def _parse_articles(raw_articles: list[Any]) -> list[NewsApiArticle]:
    articles: list[NewsApiArticle] = []
    for raw_article in raw_articles:
        try:
            articles.append(NewsApiArticle.model_validate(raw_article))
        except ValidationError:
            logger.warning("news_api.article_skipped", reason="invalid_fields")
    return articles
