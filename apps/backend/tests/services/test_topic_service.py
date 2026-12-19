import aiosqlite
import pytest

from src.models.article import ArticleLabel, ClassifiedBy, Topic
from src.repositories.article_repository import (
    get_article,
    insert_new_articles,
    list_all_articles,
    save_claude_labels,
)
from src.services.topic_service import classify_topic, label_by_rules, reclassify_articles
from tests.conftest import ArticleFactory


@pytest.mark.parametrize(
    ("title", "expected"),
    [
        ("FAA delays Part 108 rule", Topic.REGULATION),
        ("New BVLOS proposal published", Topic.REGULATION),
        ("City bans drones over parks", Topic.REGULATION),
        ("Drone crash injures two", Topic.SAFETY),
        ("Near-miss between drone and airliner", Topic.SAFETY),
        ("Startup raises funding for drone delivery", Topic.INDUSTRY),
        ("Farmers turn to agricultural drones", Topic.INDUSTRY),
        ("Troops hit by drone strike", Topic.MILITARY),
        ("Army asks FAA for drone waiver after missile test", Topic.MILITARY),
        ("Drone light show wins award", Topic.OTHER),
        ("Software warranty for drones", Topic.OTHER),
        ("Banana farm photographed from above", Topic.OTHER),
        ("Russian drone injures three in Kharkiv", Topic.MILITARY),
        ("Hezbollah drone injured two in the north", Topic.MILITARY),
        ("Ukraine startup raises funding for interceptor drones", Topic.MILITARY),
        ("Russian drones hit Odesa, killing two", Topic.MILITARY),
        ("Russian drone strikes passenger plane", Topic.MILITARY),
        ("Drone strikes kill civilians", Topic.MILITARY),
        ("Israeli startup raises funding for delivery drones", Topic.INDUSTRY),
        ("Drone strikes passenger plane near airport", Topic.SAFETY),
        ("Drone strikes helicopter over Los Angeles", Topic.SAFETY),
        ("Drone struck an aircraft on approach", Topic.SAFETY),
        ("US probes unauthorized drone near resort", Topic.SAFETY),
        ("Agency issues statement on drone incursion", Topic.SAFETY),
        ("Senate passes drone bill", Topic.REGULATION),
        ("New law limits drone flights", Topic.REGULATION),
        ("Police drone helps law enforcement find hiker", Topic.OTHER),
        ("Man and son-in-law held over farm filmed by drone", Topic.OTHER),
        ("Right-wing rally filmed by drone", Topic.OTHER),
        ("Drones hit tankers for a second day", Topic.MILITARY),
        ("Drone jamming arms race heats up", Topic.MILITARY),
        ("Government plans drone manufacturing hub", Topic.INDUSTRY),
        ("Actor to voice droid in Star Wars film", Topic.OTHER),
        ("Two held for opium farm after drone raid destroyed crop", Topic.OTHER),
        ("Futures rise as stock market opens", Topic.OTHER),
        ("Drone startup strikes deal with Walmart", Topic.INDUSTRY),
        ("Drone maker strikes a new partnership", Topic.INDUSTRY),
        ("Drone delivers defibrillator to heart attack patient", Topic.INDUSTRY),
        ("Shark attack spotted by drone", Topic.OTHER),
        ("Drone attack follows arms deal", Topic.MILITARY),
        ("", Topic.OTHER),
    ],
)
def test_title_is_classified(title: str, expected: Topic) -> None:
    assert classify_topic(title, None) == expected


def test_description_is_used() -> None:
    assert classify_topic("Big week ahead", "The FAA will publish its rule") == Topic.REGULATION


def test_words_do_not_join_across_title_and_description() -> None:
    assert classify_topic("Why remote", "ID cards matter") == Topic.OTHER


async def test_reclassify_updates_only_changed_articles(
    db: aiosqlite.Connection, make_article: ArticleFactory
) -> None:
    outdated = make_article(title="Drone crash", topic=Topic.OTHER)
    current = make_article(title="Drone show", topic=Topic.OTHER)
    await insert_new_articles([outdated, current], db)
    assert await reclassify_articles(db) == 1
    stored_article = await get_article(outdated.id, db)
    assert stored_article is not None
    assert stored_article.topic == Topic.SAFETY
    assert await reclassify_articles(db) == 0


@pytest.mark.parametrize(
    ("title", "expected"),
    [
        ("Germany's Helsing to supply Ukraine with 6,000 drones", True),
        ("UAV propeller study published", True),
        ("Unmanned aircraft rules updated", True),
        ("Quadcopter lands on roof", True),
        ("Anti-drone system unveiled", True),
        ("REQ: Native Instruments Scene: Saguaro", False),
        ("Russian central bank keeps key rate on hold at 14%", False),
        ("Android update released", False),
        # Known mistakes of the rules, which only Claude corrects.
        ('DJI Mini 5 Pro 1" CMOS 4K Camera Drone for $566 + free shipping', True),
        ("Israeli defense firm wins $200 million US Army contract", False),
    ],
)
def test_headline_decides_whether_it_is_drone_news(title: str, expected: bool) -> None:
    assert label_by_rules(title, "A drone is mentioned here").is_drone_news is expected


def test_rule_label_includes_the_topic() -> None:
    assert label_by_rules("Drone crash", None) == ArticleLabel(
        is_drone_news=True, topic=Topic.SAFETY
    )


async def test_reclassify_hides_articles_without_a_drone_headline(
    db: aiosqlite.Connection, make_article: ArticleFactory
) -> None:
    article = make_article(title="Scene: Saguaro")
    await insert_new_articles([article], db)
    assert await reclassify_articles(db) == 1
    assert await get_article(article.id, db) is None


async def test_reclassify_skips_articles_judged_by_claude(
    db: aiosqlite.Connection, make_article: ArticleFactory
) -> None:
    article = make_article(title="Firm wins contract")
    await insert_new_articles([article], db)
    claude_label = ArticleLabel(is_drone_news=True, topic=Topic.INDUSTRY)
    await save_claude_labels({article.id: claude_label}, [], db)
    assert await reclassify_articles(db) == 0
    (stored,) = await list_all_articles(db)
    assert (stored.is_drone_news, stored.topic) == (True, Topic.INDUSTRY)
    assert stored.classified_by == ClassifiedBy.CLAUDE
