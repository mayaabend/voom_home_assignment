from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

import aiosqlite
import pytest

from src.common.database import open_database
from src.models.article import Article, ArticleLabel, ClassifiedBy, Topic
from src.repositories.article_repository import (
    count_by_author,
    get_article,
    insert_new_articles,
    list_all_articles,
    list_by_author,
    list_waiting_articles,
    save_claude_labels,
    search_articles,
    update_rule_labels,
)
from tests.conftest import ArticleFactory

NOON = datetime(2026, 12, 1, 12, tzinfo=UTC)


async def find_titles(
    db: aiosqlite.Connection, query: str | None = None, topic: Topic | None = None
) -> list[str]:
    articles, _ = await search_articles(query, topic, 100, 0, db)
    return [article.title for article in articles]


async def test_articles_survive_reopening_the_database(
    database_path: Path, make_article: ArticleFactory
) -> None:
    article = make_article(description="Text", author="Jane Smith", topic=Topic.SAFETY)
    first_connection = await open_database(database_path)
    await insert_new_articles([article], first_connection)
    await first_connection.close()

    second_connection = await open_database(database_path)
    try:
        assert await get_article(article.id, second_connection) == article
    finally:
        await second_connection.close()


async def test_unknown_article_is_none(db: aiosqlite.Connection) -> None:
    assert await get_article("missing", db) is None


async def test_duplicate_url_is_ignored_and_original_kept(
    db: aiosqlite.Connection, make_article: ArticleFactory
) -> None:
    original = make_article(title="Original")
    changed_copy = make_article(title="Changed", url=original.url)
    assert await insert_new_articles([original], db) == 1
    assert await insert_new_articles([changed_copy], db) == 0
    assert await find_titles(db) == ["Original"]
    assert await find_titles(db, "changed") == []


async def test_insert_counts_only_new_articles(
    db: aiosqlite.Connection, make_article: ArticleFactory
) -> None:
    known, new = make_article(), make_article()
    await insert_new_articles([known], db)
    assert await insert_new_articles([known, new], db) == 1
    assert await insert_new_articles([], db) == 0


async def test_results_are_newest_first(
    db: aiosqlite.Connection, make_article: ArticleFactory
) -> None:
    # 13:00 at +02:00 is 11:00 UTC, so it must sort below noon UTC.
    eastern_time = datetime(2026, 12, 1, 13, tzinfo=timezone(timedelta(hours=2)))
    await insert_new_articles(
        [
            make_article(title="Middle", published_at=NOON),
            make_article(title="Oldest", published_at=eastern_time),
            make_article(title="Newest", published_at=NOON + timedelta(hours=1)),
        ],
        db,
    )
    assert await find_titles(db) == ["Newest", "Middle", "Oldest"]


async def test_every_word_must_match(
    db: aiosqlite.Connection, make_article: ArticleFactory
) -> None:
    await insert_new_articles(
        [
            make_article(title="FAA approves drone"),
            make_article(title="FAA meeting"),
            make_article(title="Drone show"),
        ],
        db,
    )
    assert await find_titles(db, "faa drone") == ["FAA approves drone"]


async def test_words_can_match_in_different_fields(
    db: aiosqlite.Connection, make_article: ArticleFactory
) -> None:
    await insert_new_articles(
        [make_article(title="Rule delayed", description="By the FAA", content_snippet="Drones")],
        db,
    )
    assert await find_titles(db, "rule faa drones") == ["Rule delayed"]


async def test_singular_finds_plural(
    db: aiosqlite.Connection, make_article: ArticleFactory
) -> None:
    await insert_new_articles([make_article(title="Drones deliver medicine")], db)
    assert await find_titles(db, "drone") == ["Drones deliver medicine"]


@pytest.mark.parametrize("query", ['"drone', "drone AND (", "title:drone*", "NEAR(", "-drone"])
async def test_search_syntax_is_treated_as_plain_text(
    query: str, db: aiosqlite.Connection, make_article: ArticleFactory
) -> None:
    await insert_new_articles([make_article(title="title and near drone")], db)
    assert await find_titles(db, query) == ["title and near drone"]


@pytest.mark.parametrize("query", [None, "", "   ", "!!!", "_"])
async def test_query_without_words_returns_everything(
    query: str | None, db: aiosqlite.Connection, make_article: ArticleFactory
) -> None:
    await insert_new_articles([make_article(), make_article()], db)
    assert len(await find_titles(db, query)) == 2


async def test_topic_and_query_combine(
    db: aiosqlite.Connection, make_article: ArticleFactory
) -> None:
    await insert_new_articles(
        [
            make_article(title="Drone crash", topic=Topic.SAFETY),
            make_article(title="Drone rule", topic=Topic.REGULATION),
            make_article(title="Plane crash", topic=Topic.SAFETY),
        ],
        db,
    )
    assert await find_titles(db, "drone", Topic.SAFETY) == ["Drone crash"]


async def test_total_counts_all_pages(
    db: aiosqlite.Connection, make_article: ArticleFactory
) -> None:
    articles = [make_article() for _ in range(25)]
    await insert_new_articles(articles, db)
    first_page, first_total = await search_articles(None, None, 20, 0, db)
    second_page, second_total = await search_articles(None, None, 20, 20, db)
    assert (len(first_page), first_total) == (20, 25)
    assert (len(second_page), second_total) == (5, 25)
    assert {article.id for article in first_page + second_page} == {a.id for a in articles}


async def test_rule_labels_change_filter_results(
    db: aiosqlite.Connection, make_article: ArticleFactory
) -> None:
    article = make_article(title="Drone rule")
    await insert_new_articles([article], db)
    label = ArticleLabel(is_drone_news=True, topic=Topic.REGULATION)
    await update_rule_labels({article.id: label}, db)
    assert await find_titles(db, "drone", Topic.REGULATION) == ["Drone rule"]
    assert await find_titles(db, None, Topic.OTHER) == []


async def test_list_by_author_excludes_current_and_respects_limit(
    db: aiosqlite.Connection, make_article: ArticleFactory
) -> None:
    articles: list[Article] = [
        make_article(author="Jane Smith", published_at=NOON + timedelta(hours=hour))
        for hour in range(4)
    ]
    await insert_new_articles([*articles, make_article(author="John Doe")], db)
    found = await list_by_author("Jane Smith", articles[3].id, 2, db)
    assert [article.id for article in found] == [articles[2].id, articles[1].id]


async def test_list_all_articles_returns_every_article(
    db: aiosqlite.Connection, make_article: ArticleFactory
) -> None:
    await insert_new_articles([make_article(), make_article()], db)
    assert len(await list_all_articles(db)) == 2


async def test_failed_batch_stores_nothing(
    db: aiosqlite.Connection, make_article: ArticleFactory
) -> None:
    first, second = make_article(), make_article(id="article-1")
    with pytest.raises(aiosqlite.IntegrityError):
        await insert_new_articles([first, second], db)
    assert not db.in_transaction
    assert await list_all_articles(db) == []


async def test_hidden_articles_are_left_out_of_every_read(
    db: aiosqlite.Connection, make_article: ArticleFactory
) -> None:
    shown = make_article(title="Drone rule", author="Jane Smith")
    hidden = make_article(title="Drone music", author="Jane Smith", is_drone_news=False)
    await insert_new_articles([shown, hidden], db)
    assert await search_articles(None, None, 100, 0, db) == ([shown], 1)
    assert await search_articles("drone", None, 100, 0, db) == ([shown], 1)
    assert await search_articles(None, Topic.OTHER, 100, 0, db) == ([shown], 1)
    assert await get_article(hidden.id, db) is None
    assert await list_by_author("Jane Smith", "other-id", 5, db) == [shown]
    assert await count_by_author("Jane Smith", db) == 1


async def test_hidden_article_is_not_stored_again(
    db: aiosqlite.Connection, make_article: ArticleFactory
) -> None:
    hidden = make_article(is_drone_news=False)
    await insert_new_articles([hidden], db)
    assert await insert_new_articles([make_article(url=hidden.url)], db) == 0
    assert await find_titles(db) == []


async def test_waiting_articles_are_newest_first_and_limited(
    db: aiosqlite.Connection, make_article: ArticleFactory
) -> None:
    oldest, newest, middle = (
        make_article(published_at=NOON + timedelta(hours=hour)) for hour in (0, 2, 1)
    )
    await insert_new_articles([oldest, newest, middle], db)
    assert await list_waiting_articles(3, 2, db) == [newest, middle]


async def test_articles_hidden_by_rules_still_wait_for_claude(
    db: aiosqlite.Connection, make_article: ArticleFactory
) -> None:
    hidden = make_article(is_drone_news=False)
    await insert_new_articles([hidden], db)
    assert await list_waiting_articles(3, 10, db) == [hidden]


async def test_claude_label_is_saved_and_article_stops_waiting(
    db: aiosqlite.Connection, make_article: ArticleFactory
) -> None:
    article = make_article(is_drone_news=False)
    await insert_new_articles([article], db)
    label = ArticleLabel(is_drone_news=True, topic=Topic.SAFETY)
    await save_claude_labels({article.id: label}, [], db)
    stored = await get_article(article.id, db)
    assert stored is not None
    assert (stored.topic, stored.classified_by) == (Topic.SAFETY, ClassifiedBy.CLAUDE)
    assert await list_waiting_articles(3, 10, db) == []


async def test_article_stops_waiting_after_three_unusable_answers(
    db: aiosqlite.Connection, make_article: ArticleFactory
) -> None:
    article = make_article()
    await insert_new_articles([article], db)
    for _ in range(3):
        assert await list_waiting_articles(3, 10, db) == [article]
        await save_claude_labels({}, [article.id], db)
    assert await list_waiting_articles(3, 10, db) == []
    assert await get_article(article.id, db) == article


async def test_rule_labels_never_replace_claude_labels(
    db: aiosqlite.Connection, make_article: ArticleFactory
) -> None:
    article = make_article()
    await insert_new_articles([article], db)
    claude_label = ArticleLabel(is_drone_news=True, topic=Topic.SAFETY)
    await save_claude_labels({article.id: claude_label}, [], db)
    rule_label = ArticleLabel(is_drone_news=False, topic=Topic.MILITARY)
    await update_rule_labels({article.id: rule_label}, db)
    stored = await get_article(article.id, db)
    assert stored is not None
    assert stored.topic == Topic.SAFETY
