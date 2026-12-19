from enum import Enum

from pydantic import BaseModel, ConfigDict

from src.models.article import Article


class ProfileStatus(str, Enum):
    FOUND = "found"
    NO_MATCH = "no_match"
    NOT_A_PERSON = "not_a_person"
    UNAVAILABLE = "unavailable"


class AuthorInfo(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    name: str | None
    profile_status: ProfileStatus
    summary: str | None
    profile_url: str | None
    other_articles: list[Article]
