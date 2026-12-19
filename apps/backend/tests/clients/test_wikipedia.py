from collections.abc import AsyncIterator

import httpx
import pytest
import respx

from src.clients.wikipedia import WIKIPEDIA_API_URL, WikipediaPage, search_pages
from src.common.errors import WikipediaError
from src.common.logger import configure_logging
from tests.conftest import LogReader

JANE_PAGE = {
    "pageid": 1,
    "title": "Jane Smith",
    "description": "American journalist",
    "extract": "Jane Smith is an American journalist.",
    "fullurl": "https://en.wikipedia.org/wiki/Jane_Smith",
}
LIST_PAGE = {
    "pageid": 2,
    "title": "Jane Smith (disambiguation)",
    "extract": "",
    "fullurl": "https://en.wikipedia.org/wiki/Jane_Smith_(disambiguation)",
    "pageprops": {"disambiguation": ""},
}


@pytest.fixture
async def http() -> AsyncIterator[httpx.AsyncClient]:
    async with httpx.AsyncClient() as client:
        yield client


@respx.mock
async def test_pages_are_parsed(http: httpx.AsyncClient) -> None:
    route = respx.get(WIKIPEDIA_API_URL).mock(
        return_value=httpx.Response(200, json={"query": {"pages": [JANE_PAGE, LIST_PAGE]}})
    )
    assert await search_pages("Jane Smith", "drone-news/1.0", http) == [
        WikipediaPage(
            title="Jane Smith",
            description="American journalist",
            summary="Jane Smith is an American journalist.",
            url="https://en.wikipedia.org/wiki/Jane_Smith",
            is_disambiguation=False,
        ),
        WikipediaPage(
            title="Jane Smith (disambiguation)",
            description=None,
            summary="",
            url="https://en.wikipedia.org/wiki/Jane_Smith_(disambiguation)",
            is_disambiguation=True,
        ),
    ]
    request = route.calls.last.request
    assert request.url.params["gsrsearch"] == "Jane Smith"
    # Enough results to notice a second journalist with the same name.
    assert request.url.params["gsrlimit"] == request.url.params["exlimit"] == "20"
    assert request.headers["User-Agent"] == "drone-news/1.0"


@respx.mock
async def test_no_results_is_an_empty_list(http: httpx.AsyncClient) -> None:
    respx.get(WIKIPEDIA_API_URL).mock(
        return_value=httpx.Response(200, json={"batchcomplete": True})
    )
    assert await search_pages("Nobody Here", "drone-news/1.0", http) == []


@respx.mock
@pytest.mark.parametrize(
    "outcome",
    [
        httpx.Response(500),
        httpx.Response(403),
        httpx.Response(429),
        httpx.Response(200, json={"error": {"code": "maxlag"}}),
        httpx.Response(200, json={"query": {"pages": [{"title": "No url"}]}}),
        httpx.Response(200, json=["unexpected"]),
        httpx.Response(200, json={"query": None}),
        httpx.Response(200, json={"query": []}),
        httpx.Response(200, json={"query": {"pages": ["unexpected"]}}),
        httpx.Response(200, text="<html>"),
        httpx.ReadTimeout("slow"),
    ],
)
async def test_failure_raises_wikipedia_error_and_is_logged(
    outcome: httpx.Response | httpx.HTTPError, http: httpx.AsyncClient, read_logs: LogReader
) -> None:
    configure_logging("INFO")
    respx.get(WIKIPEDIA_API_URL).mock(side_effect=[outcome])
    with pytest.raises(WikipediaError):
        await search_pages("Jane Smith", "drone-news/1.0", http)
    (entry,) = read_logs()
    assert entry["event"] == "wikipedia.request_failed"
    assert entry["error_code"] == "wikipedia_unavailable"
    assert "Jane" not in str(entry)
    expected_status = (
        outcome.status_code if isinstance(outcome, httpx.Response) and outcome.is_error else None
    )
    assert entry["status_code"] == expected_status
