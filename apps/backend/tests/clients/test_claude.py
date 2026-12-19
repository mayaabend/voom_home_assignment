import json
from collections.abc import Callable
from typing import Any

import httpx2
import pytest
from anthropic import AsyncAnthropic, DefaultAsyncHttpxClient

from src.clients.claude import find_author_profile
from src.common.errors import AuthorSearchError
from src.common.logger import configure_logging
from src.models.author import WebProfile
from tests.conftest import LogReader

AUTHOR_PAGE = "https://news.example.com/author/jane-smith"
OTHER_PAGE = "https://jane.example.com/"
Handler = Callable[[httpx2.Request], httpx2.Response]


def build_client(handler: Handler) -> AsyncAnthropic:
    return AsyncAnthropic(
        api_key="secret-key",
        max_retries=0,
        http_client=DefaultAsyncHttpxClient(transport=httpx2.MockTransport(handler)),
    )


def build_search(*urls: str) -> dict[str, Any]:
    return {
        "type": "web_search_tool_result",
        "tool_use_id": "search-1",
        "content": [
            {"type": "web_search_result", "url": url, "title": "Page", "encrypted_content": "abc"}
            for url in urls
        ],
    }


FAILED_SEARCH = {
    "type": "web_search_tool_result",
    "tool_use_id": "search-1",
    "content": {"type": "web_search_tool_result_error", "error_code": "unavailable"},
}


def build_answer(**overrides: object) -> dict[str, Any]:
    answer = {
        "is_reliable_match": True,
        "summary": "Jane Smith covers aviation for Example News.",
        "source_urls": [AUTHOR_PAGE],
    }
    return {
        "type": "tool_use",
        "id": "answer-1",
        "name": "submit_author_profile",
        "input": answer | overrides,
    }


def build_body(*content: dict[str, Any], stop_reason: str = "tool_use") -> dict[str, Any]:
    return {
        "id": "message-1",
        "type": "message",
        "role": "assistant",
        "model": "claude-opus-5-5",
        "content": list(content),
        "stop_reason": stop_reason,
        "stop_sequence": None,
        "usage": {
            "input_tokens": 900,
            "output_tokens": 80,
            "server_tool_use": {"web_search_requests": 1, "web_fetch_requests": 0},
        },
    }


async def search(body: dict[str, Any]) -> WebProfile | None:
    async with build_client(lambda _: httpx2.Response(200, json=body)) as client:
        return await find_author_profile("Jane Smith", "Example News", client)


async def test_profile_is_returned_with_its_sources() -> None:
    body = build_body(build_search(AUTHOR_PAGE, OTHER_PAGE), build_answer())
    assert await search(body) == WebProfile(
        summary="Jane Smith covers aviation for Example News.", source_urls=[AUTHOR_PAGE]
    )


async def test_request_names_the_author_and_publisher_and_limits_searches() -> None:
    requests: list[dict[str, Any]] = []

    def answer(request: httpx2.Request) -> httpx2.Response:
        requests.append(json.loads(request.content))
        return httpx2.Response(200, json=build_body(build_search(AUTHOR_PAGE), build_answer()))

    async with build_client(answer) as client:
        await find_author_profile("Jane Smith", "Example News", client)
    (request,) = requests
    message = request["messages"][0]["content"]
    assert "Jane Smith" in message
    assert "Example News" in message
    search_tool, answer_tool = request["tools"]
    assert search_tool["max_uses"] == 3
    assert answer_tool["strict"] is True


async def test_links_missing_from_the_search_results_are_dropped() -> None:
    body = build_body(
        build_search(AUTHOR_PAGE),
        build_answer(source_urls=["https://invented.example.com/", AUTHOR_PAGE]),
    )
    profile = await search(body)
    assert profile is not None
    assert profile.source_urls == [AUTHOR_PAGE]


@pytest.mark.parametrize(
    ("search_result", "answer"),
    [
        pytest.param(build_search(AUTHOR_PAGE), {"is_reliable_match": False}, id="not_reliable"),
        pytest.param(build_search(OTHER_PAGE), {}, id="only_invented_links"),
        pytest.param(build_search(AUTHOR_PAGE), {"source_urls": []}, id="no_links"),
        pytest.param(build_search(AUTHOR_PAGE), {"summary": " "}, id="blank_summary"),
        pytest.param(
            build_search("javascript:alert(1)"),
            {"source_urls": ["javascript:alert(1)"]},
            id="unsafe_link",
        ),
        pytest.param(build_search(), {}, id="search_found_nothing"),
    ],
)
async def test_unproven_profile_is_no_match(
    search_result: dict[str, Any], answer: dict[str, Any]
) -> None:
    assert await search(build_body(search_result, build_answer(**answer))) is None


@pytest.mark.parametrize(
    "response",
    [
        pytest.param(httpx2.Response(401, json={"error": {"type": "auth"}}), id="bad_key"),
        pytest.param(httpx2.Response(429, json={"error": {"type": "limit"}}), id="rate_limited"),
        pytest.param(httpx2.Response(500, text="broken"), id="server_error"),
        pytest.param(httpx2.Response(200, json=build_body(stop_reason="refusal")), id="declined"),
        pytest.param(
            httpx2.Response(
                200, json=build_body(build_search(AUTHOR_PAGE), stop_reason="end_turn")
            ),
            id="no_answer",
        ),
        pytest.param(
            httpx2.Response(200, json=build_body(FAILED_SEARCH, build_answer())),
            id="every_search_failed",
        ),
        pytest.param(
            httpx2.Response(200, json=build_body(build_answer(is_reliable_match=False))),
            id="never_searched",
        ),
        pytest.param(
            httpx2.Response(
                200, json=build_body(build_search(AUTHOR_PAGE), build_answer(summary=None))
            ),
            id="invalid_answer",
        ),
    ],
)
async def test_failure_raises_and_is_logged_without_private_details(
    response: httpx2.Response, read_logs: LogReader
) -> None:
    configure_logging("DEBUG")
    async with build_client(lambda _: response) as client:
        with pytest.raises(AuthorSearchError):
            await find_author_profile("Jane Smith", "Example News", client)
    (entry,) = read_logs()
    assert entry["event"] == "claude.request_failed"
    assert entry["error_code"] == "author_search_unavailable"
    assert entry["status_code"] == (response.status_code if response.is_error else None)
    assert "Jane" not in str(entry)
    assert "secret-key" not in str(entry)


async def test_timeout_raises_author_search_error() -> None:
    def time_out(request: httpx2.Request) -> httpx2.Response:
        raise httpx2.ReadTimeout("slow", request=request)

    async with build_client(time_out) as client:
        with pytest.raises(AuthorSearchError):
            await find_author_profile("Jane Smith", "Example News", client)


async def test_success_logs_what_the_search_cost(read_logs: LogReader) -> None:
    configure_logging("INFO")
    await search(build_body(build_search(AUTHOR_PAGE), build_answer()))
    (entry,) = read_logs()
    assert entry["event"] == "claude.request_completed"
    assert (entry["input_tokens"], entry["output_tokens"], entry["search_count"]) == (900, 80, 1)
    assert "Jane" not in str(entry)
