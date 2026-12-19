import re
from datetime import UTC, datetime
from typing import NamedTuple

import aiosqlite
import httpx
from anthropic import AsyncAnthropic

from src.clients import claude, wikipedia
from src.clients.wikipedia import WikipediaPage
from src.common.errors import AuthorSearchError, WikipediaError
from src.models.author import AuthorInfo, AuthorSearch, ProfileSource, ProfileStatus
from src.repositories import article_repository, author_search_repository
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


class AuthorProfile(NamedTuple):
    status: ProfileStatus
    source: ProfileSource | None = None
    summary: str | None = None
    source_urls: tuple[str, ...] = ()


async def get_author_info(
    article_id: str,
    user_agent: str,
    http: httpx.AsyncClient,
    anthropic_client: AsyncAnthropic | None,
    db: aiosqlite.Connection,
) -> AuthorInfo:
    article = await article_service.get_article(article_id, db)
    byline = article.author
    name = parse_person_name(byline, article.source_name)
    profile = (
        AuthorProfile(ProfileStatus.NOT_A_PERSON)
        if name is None
        else await _find_profile(name, article.source_name, user_agent, http, anthropic_client, db)
    )
    return AuthorInfo(
        name=name,
        profile_status=profile.status,
        profile_source=profile.source,
        summary=profile.summary,
        source_urls=list(profile.source_urls),
        stored_article_count=await article_repository.count_by_author(byline, db) if byline else 0,
        other_articles=(
            await article_repository.list_by_author(byline, article.id, MAX_OTHER_ARTICLES, db)
            if byline
            else []
        ),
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
    name: str,
    publisher: str,
    user_agent: str,
    http: httpx.AsyncClient,
    anthropic_client: AsyncAnthropic | None,
    db: aiosqlite.Connection,
) -> AuthorProfile:
    wikipedia_profile = await _search_wikipedia(name, user_agent, http)
    if wikipedia_profile.status == ProfileStatus.FOUND or anthropic_client is None:
        return wikipedia_profile
    return await _search_web(name, publisher, anthropic_client, db)


async def _search_wikipedia(name: str, user_agent: str, http: httpx.AsyncClient) -> AuthorProfile:
    try:
        pages = await wikipedia.search_pages(name, user_agent, http)
    except WikipediaError:
        # The client has logged it. The rest of the author details are still useful.
        return AuthorProfile(ProfileStatus.UNAVAILABLE)
    matches = [page for page in pages if _is_journalist_named(name, page)]
    # Two journalists with the same name cannot be told apart, so show neither.
    if len(matches) != 1:
        return AuthorProfile(ProfileStatus.NO_MATCH)
    return AuthorProfile(
        ProfileStatus.FOUND, ProfileSource.WIKIPEDIA, matches[0].summary, (matches[0].url,)
    )


async def _search_web(
    name: str, publisher: str, anthropic_client: AsyncAnthropic, db: aiosqlite.Connection
) -> AuthorProfile:
    search = await author_search_repository.get_author_search(name, publisher, db)
    if search is None:
        try:
            answer = await claude.find_author_profile(
                name, publisher, claude.AUTHOR_MODEL, anthropic_client
            )
        except AuthorSearchError:
            # The client has logged it. Nothing is saved, so the next request tries again.
            return AuthorProfile(ProfileStatus.UNAVAILABLE)
        # Every search costs money, so "nobody found" is saved too.
        search = AuthorSearch(
            author_name=name,
            publisher=publisher,
            profile=answer.profile,
            searched_at=datetime.now(UTC),
        )
        await author_search_repository.insert_author_search(search, db)
    if search.profile is None:
        return AuthorProfile(ProfileStatus.NO_MATCH)
    return AuthorProfile(
        ProfileStatus.FOUND,
        ProfileSource.WEB_SEARCH,
        search.profile.summary,
        tuple(search.profile.source_urls),
    )


def _is_journalist_named(name: str, page: WikipediaPage) -> bool:
    page_name = BRACKETED_SUFFIX.sub("", page.title)
    description = page.description or ""
    return (
        not page.is_disambiguation
        and page_name.casefold() == name.casefold()
        and JOURNALISM_ROLE.search(description) is not None
        and CANNOT_BE_AUTHOR.search(description) is None
    )
