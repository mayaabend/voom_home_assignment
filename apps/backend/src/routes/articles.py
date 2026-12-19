from datetime import datetime
from http import HTTPStatus
from typing import Annotated, Self

from fastapi import APIRouter, Query
from pydantic import BaseModel

from src.common.constants import (
    DEFAULT_PAGE_SIZE,
    MAX_PAGE,
    MAX_PAGE_SIZE,
    MAX_QUERY_LENGTH,
)
from src.common.pagination import PaginatedResponse
from src.models.article import Article, Topic
from src.models.author import AuthorInfo, ProfileSource, ProfileStatus
from src.routes.deps import (
    AnthropicDependency,
    DatabaseDependency,
    HttpDependency,
    SettingsDependency,
)
from src.routes.exception_handlers import ErrorResponse
from src.services import article_service, author_service

router = APIRouter(prefix="/articles", tags=["articles"])


class ArticleResponse(BaseModel):
    id: str
    url: str
    title: str
    source_name: str
    description: str | None
    content_snippet: str | None
    author: str | None
    image_url: str | None
    published_at: datetime
    topic: Topic

    @classmethod
    def from_article(cls, article: Article) -> Self:
        return cls(**article.model_dump(include=set(cls.model_fields)))


class AuthorResponse(BaseModel):
    name: str | None
    profile_status: ProfileStatus
    profile_source: ProfileSource | None
    summary: str | None
    source_urls: list[str]
    stored_article_count: int
    other_articles: list[ArticleResponse]

    @classmethod
    def from_author_info(cls, author: AuthorInfo) -> Self:
        return cls(
            name=author.name,
            profile_status=author.profile_status,
            profile_source=author.profile_source,
            summary=author.summary,
            source_urls=author.source_urls,
            stored_article_count=author.stored_article_count,
            other_articles=[
                ArticleResponse.from_article(article) for article in author.other_articles
            ],
        )


@router.get("")
async def list_articles(
    db: DatabaseDependency,
    q: Annotated[
        str | None,
        Query(max_length=MAX_QUERY_LENGTH, description="Articles must contain every word"),
    ] = None,
    topic: Topic | None = None,
    page: Annotated[int, Query(ge=1, le=MAX_PAGE)] = 1,
    page_size: Annotated[int, Query(ge=1, le=MAX_PAGE_SIZE)] = DEFAULT_PAGE_SIZE,
) -> PaginatedResponse[ArticleResponse]:
    articles, total = await article_service.list_articles(q, topic, page, page_size, db)
    return PaginatedResponse(
        items=[ArticleResponse.from_article(article) for article in articles],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get(
    "/{article_id}/author", responses={HTTPStatus.NOT_FOUND.value: {"model": ErrorResponse}}
)
async def get_author(
    article_id: str,
    db: DatabaseDependency,
    http: HttpDependency,
    anthropic_client: AnthropicDependency,
    settings: SettingsDependency,
) -> AuthorResponse:
    author = await author_service.get_author_info(
        article_id, settings.wikipedia_user_agent, http, anthropic_client, db
    )
    return AuthorResponse.from_author_info(author)
