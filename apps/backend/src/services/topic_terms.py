"""The vocabulary behind relevance and topic labels. Add a test headline for every change."""

import re

from src.models.article import Topic

# An article counts as drone news if its headline has one of these. Used until Claude judges it.
DRONE_TERMS: tuple[str, ...] = (
    "drone", "drones", "uav", "uavs", "uas", "unmanned aircraft", "unmanned aerial", "quadcopter",
    "quadcopters",
)  # fmt: skip

# Order matters: the first matching topic wins. Military comes first so that war reporting
# stays out of the topics that matter to people who fly drones for work.
TOPIC_TERMS: dict[Topic, tuple[str, ...]] = {
    Topic.MILITARY: (
        "war", "wartime", "warfare", "military", "army", "navy", "air force", "troops",
        "soldier", "soldiers", "missile", "missiles", "strike", "strikes", "airstrike",
        "airstrikes", "attack", "attacks", "attacked", "combat", "battlefield",
        "battlefields", "arms race", "drones hit", "weapon", "weapons", "warhead",
        "kamikaze", "frontline", "front line", "ceasefire", "pentagon", "nato",
        "defense ministry", "defence ministry", "shahed", "ukraine", "ukrainian", "russia",
        "russian", "kremlin", "hezbollah", "hamas", "houthi", "houthis", "gaza",
        "interceptor", "interceptors",
    ),
    Topic.REGULATION: (
        "faa", "easa", "caa", "part 107", "part 108", "bvlos", "remote id", "regulation",
        "regulations", "regulator", "regulators", "regulatory", "rule", "rules",
        "rulemaking", "laws", "new law", "drone law", "legislation", "lawmakers",
        "drone bill", "senate bill", "house bill", "ban", "bans", "banned", "waiver",
        "waivers", "license", "licence", "airspace restriction", "airspace restrictions",
        "no fly zone",
    ),
    Topic.SAFETY: (
        "crash", "crashes", "crashed", "collision", "collisions", "collide", "collides",
        "collided", "near miss", "near misses", "injured", "injures", "injury", "injuries",
        "accident", "accidents", "incident", "incidents", "airport disruption",
        "flights halted", "flights suspended", "airport closed", "unsafe", "hazard",
        "hazards", "safety", "incursion", "incursions", "unauthorized drone",
        "unauthorized drones",
    ),
    Topic.INDUSTRY: (
        "delivery", "deliveries", "delivers", "agriculture", "agricultural", "farming",
        "crops", "crop spraying", "mapping", "survey", "surveying", "inspection",
        "inspections", "construction", "startup", "startups", "funding", "investment",
        "investors", "acquisition", "acquires", "ipo", "revenue", "drone market",
        "manufacturing", "manufacturer", "manufacturers", "partnership", "commercial",
        "logistics", "dji", "skydio", "zipline",
    ),
}  # fmt: skip

# Phrases whose words would mislead the rules, and what they are read as instead.
MISLEADING_PHRASES: tuple[tuple[re.Pattern[str], str], ...] = (
    # "Drone strikes plane" is a collision, although "strikes" alone usually means war.
    (
        re.compile(
            r"\b(?:strikes?|struck|hits?)\s+(?:an?\s+|the\s+)?(?:\w+\s+)?"
            r"(?:planes?|airplanes?|aircraft|airliners?|helicopters?|jets?)\b",
            re.IGNORECASE,
        ),
        "collision",
    ),
    (
        re.compile(
            r"\b(?:strikes?|struck)\s+(?:an?\s+|the\s+)?(?:\w+\s+)?"
            r"(?:deals?|partnerships?|agreements?|alliances?)\b",
            re.IGNORECASE,
        ),
        "partnership",
    ),
    (re.compile(r"\b(?:heart|shark)\s+attacks?\b", re.IGNORECASE), ""),
)
