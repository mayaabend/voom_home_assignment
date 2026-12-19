from datetime import datetime, timedelta
from pathlib import Path

import aiosqlite
from pydantic import BaseModel, ConfigDict, TypeAdapter

from src.models.article import Article
from src.repositories import article_repository
from src.services.topic_service import classify_topic

SAMPLE_FILE = Path(__file__).parents[1] / "sample_articles.json"
SAMPLE_TITLE_PREFIX = "[Sample] "
SAMPLE_URL_PREFIX = "https://example.com/sample/"


class SampleArticle(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    title: str
    description: str
    source_name: str
    author: str | None
    hours_ago: int


async def load_sample_articles(now: datetime, db: aiosqlite.Connection) -> int:
    """Store the invented articles, dated relative to `now`, and return how many were new."""
    samples = TypeAdapter(list[SampleArticle]).validate_json(SAMPLE_FILE.read_text("utf-8"))
    articles = [
        _build_article(number, sample, now) for number, sample in enumerate(samples, start=1)
    ]
    return await article_repository.insert_new_articles(articles, db)


def _build_article(number: int, sample: SampleArticle, now: datetime) -> Article:
    return Article(
        id=f"sample-{number}",
        url=f"{SAMPLE_URL_PREFIX}{number}",
        title=f"{SAMPLE_TITLE_PREFIX}{sample.title}",
        source_name=sample.source_name,
        description=sample.description,
        content_snippet=None,
        author=sample.author,
        image_url=None,
        published_at=now - timedelta(hours=sample.hours_ago),
        created_at=now,
        is_drone_news=True,
        topic=classify_topic(sample.title, sample.description),
    )
