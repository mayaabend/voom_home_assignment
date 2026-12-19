from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Any

import httpx
import pytest
import respx
from pydantic import SecretStr

from src.clients.news_api import NEWS_API_URL, NewsApiArticle, fetch_latest_articles
from src.common.errors import NewsApiError
from src.common.logger import configure_logging
from tests.conftest import LogReader

API_KEY = "secret-key"
ERROR_BODY = {"status": "error", "code": "someCode", "message": "private upstream text"}


def build_raw_article(**overrides: Any) -> dict[str, Any]:  # noqa: ANN401
    raw_article: dict[str, Any] = {
        "source": {"id": None, "name": "Example News"},
        "author": "Jane Smith",
        "title": "Drone rule delayed",
        "description": "The rule is late.",
        "url": "https://example.com/rule",
        "urlToImage": "https://example.com/rule.jpg",
        "publishedAt": "2026-12-18T10:30:00Z",
        "content": "The rule… [+900 chars]",
    }
    return raw_article | overrides


def build_success(*raw_articles: Any) -> httpx.Response:  # noqa: ANN401
    body = {"status": "ok", "totalResults": len(raw_articles), "articles": list(raw_articles)}
    return httpx.Response(200, json=body)


@pytest.fixture
async def http() -> AsyncIterator[httpx.AsyncClient]:
    async with httpx.AsyncClient() as client:
        yield client


async def fetch(http: httpx.AsyncClient) -> list[NewsApiArticle]:
    return await fetch_latest_articles("drone OR UAV", "en", SecretStr(API_KEY), http)


@respx.mock
async def test_request_uses_documented_parameters(http: httpx.AsyncClient) -> None:
    route = respx.get(NEWS_API_URL).mock(return_value=build_success())
    await fetch(http)
    request = route.calls.last.request
    assert str(request.url).startswith("https://newsapi.org/v2/everything?")
    assert dict(request.url.params) == {
        "q": "drone OR UAV",
        "language": "en",
        "searchIn": "title,description",
        "sortBy": "publishedAt",
        "pageSize": "100",
        "excludeDomains": "pypi.org",
    }
    assert request.headers["X-Api-Key"] == API_KEY
    assert API_KEY not in str(request.url)


@respx.mock
async def test_articles_are_parsed(http: httpx.AsyncClient) -> None:
    respx.get(NEWS_API_URL).mock(return_value=build_success(build_raw_article()))
    assert await fetch(http) == [
        NewsApiArticle(
            title="Drone rule delayed",
            url="https://example.com/rule",
            description="The rule is late.",
            content="The rule… [+900 chars]",
            author="Jane Smith",
            image_url="https://example.com/rule.jpg",
            source_name="Example News",
            published_at=datetime(2026, 12, 18, 10, 30, tzinfo=UTC),
        )
    ]


@respx.mock
async def test_missing_optional_fields_are_allowed(http: httpx.AsyncClient) -> None:
    raw_article = {"title": "Only a title", "publishedAt": "2026-12-18T10:30:00Z", "source": None}
    respx.get(NEWS_API_URL).mock(return_value=build_success(raw_article))
    (article,) = await fetch(http)
    assert article.title == "Only a title"
    assert article.source_name is None


@respx.mock
@pytest.mark.parametrize(
    "malformed", [build_raw_article(publishedAt="not a date"), "text", None, {"title": "x"}]
)
async def test_one_malformed_article_is_skipped(
    malformed: Any,  # noqa: ANN401
    http: httpx.AsyncClient,
) -> None:
    respx.get(NEWS_API_URL).mock(return_value=build_success(malformed, build_raw_article()))
    assert [article.title for article in await fetch(http)] == ["Drone rule delayed"]


@respx.mock
@pytest.mark.parametrize(
    ("response", "code", "is_retryable"),
    [
        (httpx.Response(401, json=ERROR_BODY), "news_api_unauthorized", False),
        (httpx.Response(429, json=ERROR_BODY), "news_api_rate_limited", True),
        (httpx.Response(500), "news_api_unavailable", True),
        (httpx.Response(400, json=ERROR_BODY), "news_api_invalid_request", False),
        (httpx.Response(200, json=ERROR_BODY), "news_api_invalid_response", True),
        (httpx.Response(200, json={"status": "ok"}), "news_api_invalid_response", True),
        (httpx.Response(200, json=["unexpected"]), "news_api_invalid_response", True),
        (httpx.Response(200, text="<html>"), "news_api_invalid_response", True),
    ],
)
async def test_failure_raises_stable_code(
    response: httpx.Response, code: str, is_retryable: bool, http: httpx.AsyncClient
) -> None:
    respx.get(NEWS_API_URL).mock(return_value=response)
    with pytest.raises(NewsApiError) as error:
        await fetch(http)
    assert error.value.code == code
    assert error.value.is_retryable == is_retryable


@respx.mock
@pytest.mark.parametrize("failure", [httpx.ReadTimeout("slow"), httpx.ConnectError("down")])
async def test_network_failure_raises_unavailable(
    failure: httpx.HTTPError, http: httpx.AsyncClient
) -> None:
    respx.get(NEWS_API_URL).mock(side_effect=failure)
    with pytest.raises(NewsApiError) as error:
        await fetch(http)
    assert error.value.code == "news_api_unavailable"


@respx.mock
async def test_logs_never_contain_the_api_key(
    http: httpx.AsyncClient, read_logs: LogReader
) -> None:
    configure_logging("DEBUG")
    respx.get(NEWS_API_URL).mock(
        side_effect=[
            build_success(build_raw_article(publishedAt="bad")),
            httpx.Response(401, json=ERROR_BODY),
        ]
    )
    await fetch(http)
    with pytest.raises(NewsApiError):
        await fetch(http)

    entries = read_logs()
    assert [entry["event"] for entry in entries if entry["event"].startswith("news_api.")] == [
        "news_api.request_completed",
        "news_api.article_skipped",
        "news_api.request_failed",
    ]
    assert entries[0]["status_code"] == 200
    assert entries[0]["duration_ms"] >= 0
    assert entries[-1]["error_code"] == "news_api_unauthorized"
    assert API_KEY not in str(entries)
    assert "private upstream text" not in str(entries)


@respx.mock
async def test_text_cut_inside_an_emoji_is_cleaned(http: httpx.AsyncClient) -> None:
    # Sent as raw JSON, because half an emoji cannot be encoded by the test itself.
    raw_json = (
        r'{"status": "ok", "articles": [{"title": "Drone \ud83d", "content": "Cut \ud83d",'
        r' "publishedAt": "2026-12-18T10:30:00Z"}]}'
    )
    respx.get(NEWS_API_URL).mock(return_value=httpx.Response(200, text=raw_json))
    (article,) = await fetch(http)
    assert (article.title, article.content) == ("Drone ", "Cut ")


@respx.mock
async def test_date_outside_the_utc_range_is_skipped(http: httpx.AsyncClient) -> None:
    impossible = build_raw_article(publishedAt="0001-01-01T00:00:00+01:00")
    respx.get(NEWS_API_URL).mock(return_value=build_success(impossible, build_raw_article()))
    assert len(await fetch(http)) == 1
