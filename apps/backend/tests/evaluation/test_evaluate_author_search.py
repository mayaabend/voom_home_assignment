import json
from typing import Any

import httpx2
import pytest
from anthropic import AsyncAnthropic, DefaultAsyncHttpxClient

from evaluation.evaluate_author_search import AuthorCase, calculate_cost, evaluate_model

PAGE = "https://news.example.com/author/jane-smith"
REAL = AuthorCase(name="Jane Smith", publisher="Example News", is_real_pair=True)
MISMATCHED = AuthorCase(name="Jane Smith", publisher="Other News", is_real_pair=False)


def build_body(is_found: bool) -> dict[str, Any]:
    return {
        "id": "message-1",
        "type": "message",
        "role": "assistant",
        "model": "claude-sonnet-5-5",
        "content": [
            {
                "type": "web_search_tool_result",
                "tool_use_id": "search-1",
                "content": [
                    {
                        "type": "web_search_result",
                        "url": PAGE,
                        "title": "Page",
                        "encrypted_content": "abc",
                    }
                ],
            },
            {
                "type": "tool_use",
                "id": "answer-1",
                "name": "submit_author_profile",
                "input": {
                    "is_reliable_match": is_found,
                    "summary": "Covers aviation." if is_found else "",
                    "source_urls": [PAGE] if is_found else [],
                },
            },
        ],
        "stop_reason": "tool_use",
        "stop_sequence": None,
        "usage": {
            "input_tokens": 1000,
            "output_tokens": 100,
            "server_tool_use": {"web_search_requests": 1, "web_fetch_requests": 0},
        },
    }


async def evaluate(case: AuthorCase, response: httpx2.Response) -> list[str]:
    def answer(request: httpx2.Request) -> httpx2.Response:
        assert json.loads(request.content)["model"] == "claude-sonnet-5-5"
        return response

    client = AsyncAnthropic(
        api_key="secret-key",
        max_retries=0,
        http_client=DefaultAsyncHttpxClient(transport=httpx2.MockTransport(answer)),
    )
    async with client:
        report = await evaluate_model("claude-sonnet-5-5", [case], client)
    return report.splitlines()


async def test_profile_for_a_mismatched_pair_is_a_wrong_match() -> None:
    lines = await evaluate(MISMATCHED, httpx2.Response(200, json=build_body(is_found=True)))
    assert "  wrong matches on mismatched pairs: 1 of 1" in lines


async def test_no_profile_for_a_mismatched_pair_is_correct() -> None:
    lines = await evaluate(MISMATCHED, httpx2.Response(200, json=build_body(is_found=False)))
    assert "  wrong matches on mismatched pairs: 0 of 1" in lines


async def test_profile_of_a_real_author_is_printed_for_review() -> None:
    lines = await evaluate(REAL, httpx2.Response(200, json=build_body(is_found=True)))
    assert "  real authors found, to check by hand: 1 of 1" in lines
    assert "    - Jane Smith, Example News: Covers aviation." in lines
    assert f"        {PAGE}" in lines


async def test_failed_search_is_not_counted_as_nobody_found() -> None:
    lines = await evaluate(REAL, httpx2.Response(500, text="broken"))
    assert "  failed searches: 1" in lines
    assert "    - Jane Smith, Example News: search failed" in lines


@pytest.mark.parametrize(
    ("model", "expected"), [("claude-opus-5-5", 14.03), ("claude-sonnet-5-5", 7.03)]
)
def test_cost_includes_tokens_and_searches(model: str, expected: float) -> None:
    assert calculate_cost(model, 1_000_000, 500_000, 3) == pytest.approx(expected)
