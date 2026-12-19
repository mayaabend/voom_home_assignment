from datetime import UTC, datetime, timedelta

import aiosqlite
import pytest
from anthropic import AsyncAnthropic

from src.clients import claude
from src.clients.claude import ClassificationAnswer
from src.common.constants import CLASSIFIER_MODEL
from src.common.errors import ClassificationError
from src.models.article import Article, ArticleLabel, ClassifiedBy, Topic
from src.repositories.article_repository import (
    get_article,
    insert_new_articles,
    list_all_articles,
    list_waiting_articles,
)
from src.services.classification_service import classify_waiting_articles
from tests.conftest import ArticleFactory

NOON = datetime(2026, 12, 1, 12, tzinfo=UTC)
DRONE_NEWS = ArticleLabel(is_drone_news=True, topic=Topic.SAFETY)
NOT_DRONE_NEWS = ArticleLabel(is_drone_news=False, topic=Topic.OTHER)


class FakeClassifier:
    """Gives every article the same label, or no label, and can fail from a chosen batch on."""

    def __init__(self) -> None:
        self.batches: list[list[Article]] = []
        self.label: ArticleLabel | None = DRONE_NEWS
        self.failing_batch: int | None = None

    async def classify(
        self, articles: list[Article], model: str, client: AsyncAnthropic
    ) -> ClassificationAnswer:
        assert model == CLASSIFIER_MODEL
        self.batches.append(articles)
        if self.failing_batch is not None and len(self.batches) >= self.failing_batch:
            raise ClassificationError()
        labels = {} if self.label is None else {article.id: self.label for article in articles}
        return ClassificationAnswer(labels_by_id=labels, input_tokens=1, output_tokens=1)


@pytest.fixture
def classifier(monkeypatch: pytest.MonkeyPatch) -> FakeClassifier:
    fake_classifier = FakeClassifier()
    monkeypatch.setattr(claude, "classify_articles", fake_classifier.classify)
    return fake_classifier


@pytest.fixture
def client() -> AsyncAnthropic:
    return AsyncAnthropic(api_key="unused")


async def test_articles_are_sent_newest_first_in_batches_up_to_the_limit(
    classifier: FakeClassifier,
    client: AsyncAnthropic,
    db: aiosqlite.Connection,
    make_article: ArticleFactory,
) -> None:
    articles = [make_article(published_at=NOON - timedelta(hours=hour)) for hour in range(130)]
    await insert_new_articles(articles, db)
    assert await classify_waiting_articles(client, db) == 100
    assert [len(batch) for batch in classifier.batches] == [25, 25, 25, 25]
    assert [article.id for batch in classifier.batches for article in batch] == [
        article.id for article in articles[:100]
    ]
    assert await classify_waiting_articles(client, db) == 30
    assert await classify_waiting_articles(client, db) == 0
    assert len(classifier.batches) == 6


@pytest.mark.parametrize("label", [DRONE_NEWS, NOT_DRONE_NEWS])
async def test_claude_overrides_the_rules(
    label: ArticleLabel,
    classifier: FakeClassifier,
    client: AsyncAnthropic,
    db: aiosqlite.Connection,
    make_article: ArticleFactory,
) -> None:
    article = make_article(is_drone_news=not label.is_drone_news)
    await insert_new_articles([article], db)
    classifier.label = label
    await classify_waiting_articles(client, db)
    (stored,) = await list_all_articles(db)
    assert (stored.is_drone_news, stored.topic) == (label.is_drone_news, label.topic)
    assert stored.classified_by == ClassifiedBy.CLAUDE


async def test_unanswered_article_keeps_its_rule_label_and_is_tried_three_times(
    classifier: FakeClassifier,
    client: AsyncAnthropic,
    db: aiosqlite.Connection,
    make_article: ArticleFactory,
) -> None:
    article = make_article()
    await insert_new_articles([article], db)
    classifier.label = None
    for _ in range(4):
        assert await classify_waiting_articles(client, db) == 0
    assert len(classifier.batches) == 3
    assert await get_article(article.id, db) == article


async def test_service_failure_stops_the_pass_and_uses_no_attempts(
    classifier: FakeClassifier,
    client: AsyncAnthropic,
    db: aiosqlite.Connection,
    make_article: ArticleFactory,
) -> None:
    await insert_new_articles([make_article() for _ in range(50)], db)
    classifier.failing_batch = 1
    for _ in range(4):
        assert await classify_waiting_articles(client, db) == 0
    assert len(classifier.batches) == 4
    assert len(await list_waiting_articles(3, 100, db)) == 50


async def test_batches_saved_before_a_failure_are_kept(
    classifier: FakeClassifier,
    client: AsyncAnthropic,
    db: aiosqlite.Connection,
    make_article: ArticleFactory,
) -> None:
    await insert_new_articles([make_article() for _ in range(50)], db)
    classifier.failing_batch = 2
    assert await classify_waiting_articles(client, db) == 25
    assert len(await list_waiting_articles(3, 100, db)) == 25
