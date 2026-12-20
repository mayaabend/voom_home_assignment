class AppError(Exception):
    """Base for expected failures. `code` is stable, so clients and logs can rely on it."""

    def __init__(
        self,
        code: str,
        message: str,
        *,
        details: dict[str, str] | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.details = details or {}


class ArticleNotFoundError(AppError):
    def __init__(self, article_id: str) -> None:
        super().__init__(
            "article_not_found", "Article not found", details={"article_id": article_id}
        )


class NewsApiError(AppError):
    def __init__(self, code: str) -> None:
        super().__init__(code, "News API request failed")


class AuthorSearchError(AppError):
    def __init__(self) -> None:
        super().__init__("author_search_unavailable", "Author search failed")


class ClassificationError(AppError):
    def __init__(self) -> None:
        super().__init__("classification_unavailable", "Article classification failed")


class WikipediaError(AppError):
    def __init__(self) -> None:
        super().__init__("wikipedia_unavailable", "Wikipedia request failed")
