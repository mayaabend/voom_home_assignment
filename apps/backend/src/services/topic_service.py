import re

import aiosqlite

from src.models.article import Topic
from src.repositories import article_repository
from src.services.topic_terms import AIRCRAFT_COLLISION_PATTERN, TOPIC_TERMS


def _compile_terms(terms: tuple[str, ...]) -> re.Pattern[str]:
    # "near miss" also matches "near-miss", but never words on separate lines.
    alternatives = "|".join(re.escape(term).replace(r"\ ", "[ -]") for term in terms)
    return re.compile(rf"\b(?:{alternatives})\b", re.IGNORECASE)


COLLISION_REPLACEMENT = "collision"

TOPIC_PATTERNS = {topic: _compile_terms(terms) for topic, terms in TOPIC_TERMS.items()}


def classify_topic(title: str, description: str | None) -> Topic:
    text = AIRCRAFT_COLLISION_PATTERN.sub(COLLISION_REPLACEMENT, f"{title}\n{description or ''}")
    return next(
        (topic for topic, pattern in TOPIC_PATTERNS.items() if pattern.search(text)), Topic.OTHER
    )


async def reclassify_articles(db: aiosqlite.Connection) -> int:
    """Apply the current rules to stored articles and return how many changed topic."""
    changed_topics = {
        article.id: topic
        for article in await article_repository.list_all_articles(db)
        if (topic := classify_topic(article.title, article.description)) != article.topic
    }
    await article_repository.update_topics(changed_topics, db)
    return len(changed_topics)
