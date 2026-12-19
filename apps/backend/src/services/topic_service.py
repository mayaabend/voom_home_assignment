import re

import aiosqlite

from src.models.article import Topic
from src.repositories import article_repository

# Order matters: the first matching topic wins. Military comes first so that war reporting
# stays out of the topics that matter to people who fly drones for work.
TOPIC_TERMS: dict[Topic, tuple[str, ...]] = {
    Topic.MILITARY: (
        "war", "wars", "wartime", "warfare", "military", "army", "navy", "air force", "troops",
        "soldier", "soldiers", "missile", "missiles", "strike", "strikes", "airstrike",
        "airstrikes", "attack", "attacks", "attacked", "combat", "battlefield", "weapon",
        "weapons", "warhead", "kamikaze", "frontline", "front line", "ceasefire", "pentagon",
        "nato", "defense ministry", "defence ministry", "shahed", "ukraine", "ukrainian", "russia",
        "russian", "kremlin", "hezbollah", "hamas", "houthi", "houthis", "gaza", "interceptor",
        "interceptors",
    ),
    Topic.REGULATION: (
        "faa", "easa", "caa", "part 107", "part 108", "bvlos", "remote id", "regulation",
        "regulations", "regulator", "regulators", "regulatory", "rule", "rules", "rulemaking",
        "laws", "new law", "drone law", "legislation", "lawmakers", "drone bill", "senate bill",
        "house bill", "ban", "bans", "banned", "waiver",
        "waivers", "license", "licence", "airspace restriction", "airspace restrictions",
        "no fly zone",
    ),
    Topic.SAFETY: (
        "crash", "crashes", "crashed", "collision", "collisions", "collide", "collides",
        "collided", "near miss", "near misses", "injured", "injures", "injury", "injuries",
        "accident", "accidents", "incident", "incidents", "airport disruption", "flights halted",
        "flights suspended", "airport closed", "unsafe", "hazard", "hazards", "safety",
        "incursion", "incursions", "unauthorized drone", "unauthorized drones",
    ),
    Topic.INDUSTRY: (
        "delivery", "deliveries", "delivers", "agriculture", "agricultural", "farming", "crop",
        "crops", "mapping", "survey", "surveying", "inspection", "inspections", "construction",
        "startup", "startups", "funding", "investment", "investors", "acquisition", "acquires",
        "ipo", "revenue", "market", "partnership", "commercial", "logistics", "dji", "skydio",
        "zipline",
    ),
}  # fmt: skip


def _compile_terms(terms: tuple[str, ...]) -> re.Pattern[str]:
    # "near miss" also matches "near-miss", but never words on separate lines.
    alternatives = "|".join(re.escape(term).replace(r"\ ", "[ -]") for term in terms)
    return re.compile(rf"\b(?:{alternatives})\b", re.IGNORECASE)


# "Drone strikes plane" is a collision, although "strikes" alone usually means war.
AIRCRAFT_COLLISION_PATTERN = re.compile(
    r"\b(?:strikes?|struck|hits?)\s+(?:an?\s+|the\s+)?(?:\w+\s+)?"
    r"(?:planes?|airplanes?|aircraft|airliners?|helicopters?|jets?)\b",
    re.IGNORECASE,
)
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
