from datetime import datetime
from enum import Enum

from pydantic import BaseModel, ConfigDict


class Topic(str, Enum):
    MILITARY = "military"
    REGULATION = "regulation"
    SAFETY = "safety"
    INDUSTRY = "industry"
    OTHER = "other"


class ClassifiedBy(str, Enum):
    RULES = "rules"
    CLAUDE = "claude"


class ArticleLabel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    is_drone_news: bool
    topic: Topic


class Article(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str
    url: str
    title: str
    source_name: str
    description: str | None
    content_snippet: str | None
    author: str | None
    image_url: str | None
    published_at: datetime
    created_at: datetime
    is_drone_news: bool
    topic: Topic
    classified_by: ClassifiedBy = ClassifiedBy.RULES
