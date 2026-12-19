from src.common.errors import ArticleNotFoundError, NewsApiError, WikipediaError


def test_errors_expose_stable_codes() -> None:
    assert ArticleNotFoundError("abc").code == "article_not_found"
    assert ArticleNotFoundError("abc").details == {"article_id": "abc"}
    assert NewsApiError("news_api_rate_limited", is_retryable=True).code == "news_api_rate_limited"
    assert NewsApiError("news_api_rate_limited", is_retryable=True).is_retryable
    assert WikipediaError().code == "wikipedia_unavailable"
