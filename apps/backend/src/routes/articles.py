from datetime import datetime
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
from src.routes.deps import DatabaseDependency
from src.services import article_service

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
