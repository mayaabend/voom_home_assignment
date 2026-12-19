from datetime import datetime
from enum import Enum

from pydantic import BaseModel, ConfigDict

from src.models.article import Article


class ProfileStatus(str, Enum):
    FOUND = "found"
    NO_MATCH = "no_match"
    NOT_A_PERSON = "not_a_person"
    UNAVAILABLE = "unavailable"


class ProfileSource(str, Enum):
    WIKIPEDIA = "wikipedia"
    WEB_SEARCH = "web_search"


class WebProfile(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    summary: str
    source_urls: list[str]


class AuthorSearch(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    author_name: str
    publisher: str
    # None means the search worked but found no reliable profile.
    profile: WebProfile | None
    searched_at: datetime


class AuthorInfo(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    name: str | None
    profile_status: ProfileStatus
    profile_source: ProfileSource | None
    summary: str | None
    source_urls: list[str]
    stored_article_count: int
    other_articles: list[Article]
