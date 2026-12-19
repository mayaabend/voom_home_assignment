"""Behavior shared by every endpoint: error format, request ids and request logs."""

import pytest
from fastapi.testclient import TestClient

from src.common.errors import ArticleNotFoundError
from src.services import article_service
from tests.conftest import LogReader


def make_listing_fail(monkeypatch: pytest.MonkeyPatch, error: Exception) -> None:
    async def fail(*_: object) -> None:
        raise error

    monkeypatch.setattr(article_service, "list_articles", fail)


def test_unknown_api_path_returns_404_in_error_format(client: TestClient) -> None:
    response = client.get("/api/missing")
    assert response.status_code == 404
    assert response.json() == {"error": {"code": "not_found", "message": "Not found"}}


def test_wrong_method_returns_405_in_error_format(client: TestClient) -> None:
    response = client.post("/api/articles")
    assert response.status_code == 405
    assert response.json()["error"]["code"] == "method_not_allowed"


def test_known_error_keeps_its_code(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    make_listing_fail(monkeypatch, ArticleNotFoundError("abc"))
    response = client.get("/api/articles")
    assert response.status_code == 404
    assert response.json() == {
        "error": {"code": "article_not_found", "message": "Article not found"}
    }


def test_unexpected_error_hides_details(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, read_logs: LogReader
) -> None:
    make_listing_fail(monkeypatch, RuntimeError("private detail"))
    read_logs()
    response = client.get("/api/articles")
    assert response.status_code == 500
    assert response.json() == {
        "error": {"code": "internal_error", "message": "Something went wrong"}
    }
    (entry,) = read_logs()
    assert (entry["event"], entry["error_type"]) == ("http.request_failed", "RuntimeError")
    assert "Traceback" in entry["exception"]
    assert entry["request_id"] == response.headers["X-Request-ID"]


def test_every_response_has_its_own_request_id(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    responses = [client.get("/api/status"), client.get("/api/status"), client.get("/api/missing")]
    make_listing_fail(monkeypatch, RuntimeError())
    responses.append(client.get("/api/articles"))
    assert len({response.headers["X-Request-ID"] for response in responses}) == 4


def test_request_log_has_matching_id_and_duration(client: TestClient, read_logs: LogReader) -> None:
    read_logs()
    response = client.get("/api/status")
    (entry,) = read_logs()
    assert entry["event"] == "http.request_completed"
    assert (entry["method"], entry["path"], entry["status_code"]) == ("GET", "/api/status", 200)
    assert entry["duration_ms"] >= 0
    assert entry["request_id"] == response.headers["X-Request-ID"]


def test_search_text_is_not_logged(client: TestClient, read_logs: LogReader) -> None:
    read_logs()
    client.get("/api/articles?q=privatesearch")
    client.get("/api/articles?page=0&q=privatesearch")
    entries = read_logs()
    assert [entry["status_code"] for entry in entries] == [200, 422]
    assert "privatesearch" not in str(entries)
