import re

import aiosqlite
import httpx

from src.clients import wikipedia
from src.clients.wikipedia import WikipediaPage
from src.common.errors import WikipediaError
from src.models.author import AuthorInfo, ProfileStatus
from src.repositories import article_repository
from src.services import article_service

MAX_OTHER_ARTICLES = 5
MIN_NAME_WORDS = 2
# Longer bylines are usually page text that the publisher's site exposed by mistake.
MAX_NAME_WORDS = 5

LEADING_BY = re.compile(r"^by\s+", re.IGNORECASE)
ADDRESS = re.compile(r"@|://|\bwww\.", re.IGNORECASE)
NAME_SEPARATOR = re.compile(r"[,;|/&]|\s+and\s+", re.IGNORECASE)
BRACKETED_SUFFIX = re.compile(r"\s*\([^)]*\)$")
# Film and video editors are not journalists, and often share names with them.
JOURNALISM_ROLE = re.compile(
    r"\b(?:journalist|reporter|correspondent|columnist|(?<!film )(?<!video )(?<!sound )editor)\b",
    re.IGNORECASE,
)
# Descriptions such as "American journalist (1904–1980)" or "Fictional reporter".
CANNOT_BE_AUTHOR = re.compile(r"\d{4}\s*[–-]\s*\d{4}|\bdied\b|\bfictional\b", re.IGNORECASE)


async def get_author_info(
    article_id: str, user_agent: str, http: httpx.AsyncClient, db: aiosqlite.Connection
) -> AuthorInfo:
    article = await article_service.get_article(article_id, db)
    other_articles = (
        await article_repository.list_by_author(article.author, article.id, MAX_OTHER_ARTICLES, db)
        if article.author
        else []
    )
    name = parse_person_name(article.author, article.source_name)
    profile_status, page = (
        (ProfileStatus.NOT_A_PERSON, None)
        if name is None
        else await _find_profile(name, user_agent, http)
    )
    return AuthorInfo(
        name=name,
        profile_status=profile_status,
        summary=page.summary if page else None,
        profile_url=page.url if page else None,
        other_articles=other_articles,
    )


def parse_person_name(byline: str | None, source_name: str) -> str | None:
    """Return the first person named in a byline, or None if it does not name a person."""
    if not byline or ADDRESS.search(byline):
        return None
    first_author = NAME_SEPARATOR.split(LEADING_BY.sub("", byline.strip()))[0]
    words = first_author.split()
    name = " ".join(words)
    is_source = name.casefold() == source_name.casefold()
    if is_source or not MIN_NAME_WORDS <= len(words) <= MAX_NAME_WORDS:
        return None
    return name


async def _find_profile(
    name: str, user_agent: str, http: httpx.AsyncClient
) -> tuple[ProfileStatus, WikipediaPage | None]:
    try:
        pages = await wikipedia.search_pages(name, user_agent, http)
    except WikipediaError:
        # The client has logged it. The rest of the author details are still useful.
        return ProfileStatus.UNAVAILABLE, None
    matches = [page for page in pages if _is_journalist_named(name, page)]
    # Two journalists with the same name cannot be told apart, so show neither.
    if len(matches) != 1:
        return ProfileStatus.NO_MATCH, None
    return ProfileStatus.FOUND, matches[0]


def _is_journalist_named(name: str, page: WikipediaPage) -> bool:
    page_name = BRACKETED_SUFFIX.sub("", page.title)
    description = page.description or ""
    return (
        not page.is_disambiguation
        and page_name.casefold() == name.casefold()
        and JOURNALISM_ROLE.search(description) is not None
        and CANNOT_BE_AUTHOR.search(description) is None
    )
