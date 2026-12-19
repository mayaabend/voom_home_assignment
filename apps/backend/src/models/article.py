from datetime import datetime
from enum import Enum

from pydantic import BaseModel, ConfigDict


class Topic(str, Enum):
    MILITARY = "military"
    REGULATION = "regulation"
    SAFETY = "safety"
    INDUSTRY = "industry"
    OTHER = "other"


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
    topic: Topic
