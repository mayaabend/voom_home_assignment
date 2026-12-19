from evaluation.evaluate_classifier import LabelledArticle, calculate_cost, score_labels
from src.models.article import ArticleLabel, Topic


def build_labelled(title: str, topic: Topic | None) -> LabelledArticle:
    return LabelledArticle(
        url=f"https://example.com/{title}",
        title=title,
        description=None,
        source_name="Example News",
        group="practice",
        is_drone_news=topic is not None,
        topic=topic,
    )


def test_each_kind_of_mistake_is_listed_once() -> None:
    articles = [
        build_labelled("correct", Topic.SAFETY),
        build_labelled("correctly hidden", None),
        build_labelled("should be hidden", None),
        build_labelled("should be shown", Topic.SAFETY),
        build_labelled("other topic", Topic.SAFETY),
    ]
    labels = [
        ArticleLabel(is_drone_news=True, topic=Topic.SAFETY),
        # The topic of a hidden article never reaches a reader, so it is not scored.
        ArticleLabel(is_drone_news=False, topic=Topic.MILITARY),
        ArticleLabel(is_drone_news=True, topic=Topic.OTHER),
        ArticleLabel(is_drone_news=False, topic=Topic.OTHER),
        ArticleLabel(is_drone_news=True, topic=Topic.MILITARY),
    ]
    score = score_labels(articles, labels)
    assert score.wrongly_shown == ["should be hidden"]
    assert score.wrongly_hidden == ["should be shown"]
    assert score.wrong_topics == ["other topic: military instead of safety"]


def test_cost_uses_prices_per_million_tokens() -> None:
    assert calculate_cost("claude-opus-5-5", 1_000_000, 500_000) == 14.0
