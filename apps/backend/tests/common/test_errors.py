from src.common.errors import ArticleNotFoundError, NewsApiError, WikipediaError


def test_errors_expose_stable_codes() -> None:
    assert ArticleNotFoundError("abc").code == "article_not_found"
    assert ArticleNotFoundError("abc").details == {"article_id": "abc"}
    assert NewsApiError("news_api_rate_limited").code == "news_api_rate_limited"
    assert WikipediaError().code == "wikipedia_unavailable"
