"""Compare the word rules and Claude on hand-labelled articles. Costs money on every run.

Run with `make evaluate GROUP=test`.
"""

import asyncio
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from anthropic import AsyncAnthropic
from pydantic import BaseModel, ConfigDict, TypeAdapter

from src.clients.claude import classify_articles
from src.common.settings import get_settings
from src.models.article import Article, ArticleLabel, Topic
from src.services.topic_service import label_by_rules

LABELLED_FILE = Path(__file__).parent / "labelled_articles.json"
ARTICLES_PER_REQUEST = 25
# US dollars per million input and output tokens.
MODEL_PRICES = {"claude-haiku-5-5": (0.10, 0.50), "claude-opus-5-5": (4.0, 20.0)}


class LabelledArticle(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    url: str
    title: str
    description: str | None
    source_name: str
    # Instructions are written with the practice articles and measured on the test ones.
    group: Literal["practice", "test"]
    is_drone_news: bool
    topic: Topic | None


class Score(BaseModel):
    wrongly_shown: list[str]
    wrongly_hidden: list[str]
    wrong_topics: list[str]


def score_labels(articles: list[LabelledArticle], labels: list[ArticleLabel]) -> Score:
    pairs = list(zip(articles, labels, strict=True))
    return Score(
        wrongly_shown=[
            article.title
            for article, label in pairs
            if label.is_drone_news and not article.is_drone_news
        ],
        wrongly_hidden=[
            article.title
            for article, label in pairs
            if article.is_drone_news and not label.is_drone_news
        ],
        wrong_topics=[
            f"{article.title}: {label.topic.value} instead of {article.topic.value}"
            for article, label in pairs
            if label.is_drone_news
            and article.is_drone_news
            and article.topic is not None
            and label.topic != article.topic
        ],
    )


def calculate_cost(model: str, input_tokens: int, output_tokens: int) -> float:
    input_price, output_price = MODEL_PRICES[model]
    return (input_tokens * input_price + output_tokens * output_price) / 1_000_000


async def evaluate_model(
    model: str, labelled_articles: list[LabelledArticle], client: AsyncAnthropic
) -> None:
    articles = [_to_article(labelled) for labelled in labelled_articles]
    answers = await asyncio.gather(
        *(
            classify_articles(articles[start : start + ARTICLES_PER_REQUEST], model, client)
            for start in range(0, len(articles), ARTICLES_PER_REQUEST)
        )
    )
    claude_labels = {
        article_id: label for answer in answers for article_id, label in answer.labels_by_id.items()
    }
    cost = calculate_cost(
        model,
        sum(answer.input_tokens for answer in answers),
        sum(answer.output_tokens for answer in answers),
    )
    # The app keeps the rule label of an article Claude did not answer, so score it the same way.
    labels = [
        claude_labels.get(article.id, label_by_rules(article.title, article.description))
        for article in articles
    ]
    _print_score(model, score_labels(labelled_articles, labels))
    print(f"  unanswered: {len(articles) - len(claude_labels)}, cost: ${cost:.4f}")


def _to_article(labelled: LabelledArticle) -> Article:
    now = datetime.now(UTC)
    return Article(
        id=labelled.url,
        url=labelled.url,
        title=labelled.title,
        source_name=labelled.source_name,
        description=labelled.description,
        content_snippet=None,
        author=None,
        image_url=None,
        published_at=now,
        created_at=now,
        is_drone_news=True,
        topic=Topic.OTHER,
    )


def _print_score(name: str, score: Score) -> None:
    print(f"\n{name}")
    for kind, titles in score:
        print(f"  {kind}: {len(titles)}")
        for title in titles:
            print(f"    - {title}")


async def main(group: str) -> None:
    labelled_articles = [
        article
        for article in TypeAdapter(list[LabelledArticle]).validate_json(
            LABELLED_FILE.read_text("utf-8")
        )
        if article.group == group
    ]
    api_key = get_settings().anthropic_api_key
    if not labelled_articles or api_key is None:
        raise SystemExit("Needs GROUP=practice or GROUP=test, and ANTHROPIC_API_KEY")
    print(f"{len(labelled_articles)} {group} articles")
    rule_labels = [
        label_by_rules(article.title, article.description) for article in labelled_articles
    ]
    _print_score("word rules", score_labels(labelled_articles, rule_labels))
    async with AsyncAnthropic(api_key=api_key.get_secret_value()) as client:
        await asyncio.gather(
            *(evaluate_model(model, labelled_articles, client) for model in MODEL_PRICES)
        )


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else "test"))
