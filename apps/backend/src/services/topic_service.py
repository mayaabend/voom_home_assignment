import re

import aiosqlite

from src.models.article import ArticleLabel, Topic
from src.repositories import article_repository
from src.services.topic_terms import MISLEADING_PHRASES, TOPIC_TERMS


def _compile_terms(terms: tuple[str, ...]) -> re.Pattern[str]:
    # "near miss" also matches "near-miss", but never words on separate lines.
    alternatives = "|".join(re.escape(term).replace(r"\ ", "[ -]") for term in terms)
    return re.compile(rf"\b(?:{alternatives})\b", re.IGNORECASE)


TOPIC_PATTERNS = {topic: _compile_terms(terms) for topic, terms in TOPIC_TERMS.items()}


def classify_topic(title: str, description: str | None) -> Topic:
    text = f"{title}\n{description or ''}"
    for phrase, replacement in MISLEADING_PHRASES:
        text = phrase.sub(replacement, text)
    return next(
        (topic for topic, pattern in TOPIC_PATTERNS.items() if pattern.search(text)), Topic.OTHER
    )


async def reclassify_articles(db: aiosqlite.Connection) -> int:
    """Apply the current rules to stored articles and return how many changed topic."""
    changed_topics = {
        article.id: ArticleLabel(is_drone_news=article.is_drone_news, topic=topic)
        for article in await article_repository.list_all_articles(db)
        if (topic := classify_topic(article.title, article.description)) != article.topic
    }
    await article_repository.update_rule_labels(changed_topics, db)
    return len(changed_topics)
