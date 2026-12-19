import re

import aiosqlite

from src.models.article import ArticleLabel, ClassifiedBy, Topic
from src.repositories import article_repository
from src.services.topic_terms import DRONE_TERMS, MISLEADING_PHRASES, TOPIC_TERMS


def _compile_terms(terms: tuple[str, ...]) -> re.Pattern[str]:
    # "near miss" also matches "near-miss", but never words on separate lines.
    alternatives = "|".join(re.escape(term).replace(r"\ ", "[ -]") for term in terms)
    return re.compile(rf"\b(?:{alternatives})\b", re.IGNORECASE)


DRONE_PATTERN = _compile_terms(DRONE_TERMS)
TOPIC_PATTERNS = {topic: _compile_terms(terms) for topic, terms in TOPIC_TERMS.items()}


def classify_topic(title: str, description: str | None) -> Topic:
    text = f"{title}\n{description or ''}"
    for phrase, replacement in MISLEADING_PHRASES:
        text = phrase.sub(replacement, text)
    return next(
        (topic for topic, pattern in TOPIC_PATTERNS.items() if pattern.search(text)), Topic.OTHER
    )


def label_by_rules(title: str, description: str | None) -> ArticleLabel:
    # Descriptions often mention drones in passing, so only the headline decides relevance.
    return ArticleLabel(
        is_drone_news=DRONE_PATTERN.search(title) is not None,
        topic=classify_topic(title, description),
    )


async def reclassify_articles(db: aiosqlite.Connection) -> int:
    """Apply the current rules to articles Claude has not judged, and return how many changed."""
    changed_labels = {
        article.id: label
        for article in await article_repository.list_all_articles(db)
        if article.classified_by == ClassifiedBy.RULES
        and (label := label_by_rules(article.title, article.description))
        != ArticleLabel(is_drone_news=article.is_drone_news, topic=article.topic)
    }
    await article_repository.update_rule_labels(changed_labels, db)
    return len(changed_labels)
