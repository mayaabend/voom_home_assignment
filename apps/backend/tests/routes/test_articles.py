from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from src.clients import wikipedia
from src.clients.wikipedia import WikipediaPage
from src.models.article import Topic
from tests.conftest import ArticleFactory
from tests.routes.conftest import ClientStarter, Seeder

NOON = datetime(2026, 12, 1, 12, tzinfo=UTC)


def test_articles_default_to_20_newest(
    seed: Seeder, start_client: ClientStarter, make_article: ArticleFactory
) -> None:
    seed([make_article(published_at=NOON + timedelta(minutes=minute)) for minute in range(25)])
    with start_client() as client:
        body = client.get("/api/articles").json()
    assert (body["total"], body["page"], body["page_size"]) == (25, 1, 20)
    published_times = [article["published_at"] for article in body["items"]]
    assert len(published_times) == 20
    assert published_times[0] == "2026-12-01T12:24:00Z"
    assert published_times == sorted(published_times, reverse=True)


def test_article_fields(
    seed: Seeder, start_client: ClientStarter, make_article: ArticleFactory
) -> None:
    article = make_article(title="Drone crash", topic=Topic.SAFETY, author="Jane Smith")
    seed([article])
    with start_client() as client:
        (item,) = client.get("/api/articles").json()["items"]
    assert item == article.model_dump(
        mode="json", exclude={"created_at", "is_drone_news", "classified_by"}
    )


def test_filters_by_keywords_and_topic(
    seed: Seeder, start_client: ClientStarter, make_article: ArticleFactory
) -> None:
    seed(
        [
            make_article(title="Drone crash at airport", topic=Topic.SAFETY),
            make_article(title="Drone crash", topic=Topic.SAFETY),
            make_article(title="Drone law at airport", topic=Topic.REGULATION),
        ]
    )
    with start_client() as client:
        body = client.get("/api/articles", params={"q": "airport", "topic": "safety"}).json()
    assert [article["title"] for article in body["items"]] == ["Drone crash at airport"]


def test_page_past_the_end_is_empty_with_total(
    seed: Seeder, start_client: ClientStarter, make_article: ArticleFactory
) -> None:
    seed([make_article()])
    with start_client() as client:
        body = client.get("/api/articles?page=9").json()
    assert (body["items"], body["total"], body["page"]) == ([], 1, 9)


@pytest.mark.parametrize(
    "query_string",
    [
        "page=0",
        "page=abc",
        "page=99999999999999999999999",
        "page_size=0",
        "page_size=101",
        "topic=sport",
        "q=" + "a" * 201,
    ],
)
def test_invalid_input_returns_422_in_error_format(query_string: str, client: TestClient) -> None:
    response = client.get(f"/api/articles?{query_string}")
    assert response.status_code == 422
    assert response.json() == {
        "error": {
            "code": "invalid_request",
            "message": f"Invalid value for: {query_string.split('=')[0]}",
        }
    }


def test_author_endpoint_returns_profile_and_other_articles(
    seed: Seeder,
    start_client: ClientStarter,
    make_article: ArticleFactory,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def find_nothing(*_: object) -> list[WikipediaPage]:
        return []

    monkeypatch.setattr(wikipedia, "search_pages", find_nothing)
    article, other_article = (
        make_article(author="By Jane Smith"),
        make_article(author="By Jane Smith"),
    )
    seed([article, other_article])
    with start_client() as client:
        response = client.get(f"/api/articles/{article.id}/author")
    assert response.status_code == 200
    assert response.json() == {
        "name": "Jane Smith",
        "profile_status": "no_match",
        "profile_source": None,
        "summary": None,
        "source_urls": [],
        "stored_article_count": 2,
        "other_articles": [
            other_article.model_dump(
                mode="json", exclude={"created_at", "is_drone_news", "classified_by"}
            )
        ],
    }


def test_author_of_unknown_article_returns_404(client: TestClient) -> None:
    response = client.get("/api/articles/missing/author")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "article_not_found"


def test_author_of_a_hidden_article_is_not_found(
    seed: Seeder, start_client: ClientStarter, make_article: ArticleFactory
) -> None:
    hidden = make_article(title="Scene: Saguaro", author="Jane Smith", is_drone_news=False)
    seed([hidden])
    with start_client() as client:
        response = client.get(f"/api/articles/{hidden.id}/author")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "article_not_found"
