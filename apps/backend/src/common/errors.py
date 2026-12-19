class AppError(Exception):
    """Base for expected failures. `code` is stable, so clients and logs can rely on it."""

    def __init__(
        self,
        code: str,
        message: str,
        *,
        is_retryable: bool = False,
        details: dict[str, str] | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.is_retryable = is_retryable
        self.details = details or {}


class ArticleNotFoundError(AppError):
    def __init__(self, article_id: str) -> None:
        super().__init__(
            "article_not_found", "Article not found", details={"article_id": article_id}
        )


class NewsApiError(AppError):
    def __init__(self, code: str, *, is_retryable: bool = False) -> None:
        super().__init__(code, "News API request failed", is_retryable=is_retryable)


class AuthorSearchError(AppError):
    def __init__(self) -> None:
        super().__init__("author_search_unavailable", "Author search failed", is_retryable=True)


class ClassificationError(AppError):
    def __init__(self) -> None:
        super().__init__(
            "classification_unavailable", "Article classification failed", is_retryable=True
        )


class WikipediaError(AppError):
    def __init__(self) -> None:
        super().__init__("wikipedia_unavailable", "Wikipedia request failed", is_retryable=True)
