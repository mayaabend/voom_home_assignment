from collections.abc import AsyncIterator

import aiosqlite
import httpx
import pytest

from src.clients import wikipedia
from src.clients.wikipedia import WikipediaPage
from src.common.errors import ArticleNotFoundError, WikipediaError
from src.models.author import AuthorInfo, ProfileStatus
from src.repositories.article_repository import insert_new_articles
from src.services.author_service import get_author_info, parse_person_name
from tests.conftest import ArticleFactory


class FakeWikipedia:
    def __init__(self) -> None:
        self.outcome: list[WikipediaPage] | Exception = []
        self.searched_names: list[str] = []

    async def search(self, name: str, *_: object) -> list[WikipediaPage]:
        self.searched_names.append(name)
        if isinstance(self.outcome, Exception):
            raise self.outcome
        return self.outcome


@pytest.fixture
def fake_wikipedia(monkeypatch: pytest.MonkeyPatch) -> FakeWikipedia:
    fake = FakeWikipedia()
    monkeypatch.setattr(wikipedia, "search_pages", fake.search)
    return fake


@pytest.fixture
async def http() -> AsyncIterator[httpx.AsyncClient]:
    async with httpx.AsyncClient() as client:
        yield client


def build_page(
    title: str = "Jane Smith",
    description: str | None = "American journalist",
    is_disambiguation: bool = False,
) -> WikipediaPage:
    return WikipediaPage(
        title=title,
        description=description,
        summary="Jane Smith is a journalist.",
        url="https://en.wikipedia.org/wiki/Jane_Smith",
        is_disambiguation=is_disambiguation,
    )


@pytest.mark.parametrize(
    ("byline", "expected"),
    [
        ("By Jane Smith", "Jane Smith"),
        ("  jane   smith ", "jane smith"),
        ("Jane Smith, John Doe", "Jane Smith"),
        ("Jane Smith and John Doe", "Jane Smith"),
        ("Jane Smith | Reuters", "Jane Smith"),
        ("Byron Smith", "Byron Smith"),
        ("Ana Anderson", "Ana Anderson"),
        ("Reuters", None),
        ("jane@example.com (Jane Smith)", None),
        ("https://example.com/jane smith", None),
        ("www.example.com Jane Smith", None),
        ("Drone Daily", None),
        ("Save Comments Share Aa + Text Size Small Medium Large", None),
        ("", None),
        (None, None),
    ],
)
def test_byline_is_cleaned(byline: str | None, expected: str | None) -> None:
    assert parse_person_name(byline, "Drone Daily") == expected


async def look_up(
    db: aiosqlite.Connection,
    http: httpx.AsyncClient,
    make_article: ArticleFactory,
    author: str | None = "Jane Smith",
) -> AuthorInfo:
    article = make_article(author=author)
    await insert_new_articles([article], db)
    return await get_author_info(article.id, "drone-news/1.0", http, db)


@pytest.mark.parametrize("title", ["Jane Smith", "jane smith", "Jane Smith (journalist)"])
async def test_journalist_with_exact_name_is_found(
    title: str,
    fake_wikipedia: FakeWikipedia,
    db: aiosqlite.Connection,
    http: httpx.AsyncClient,
    make_article: ArticleFactory,
) -> None:
    fake_wikipedia.outcome = [build_page(title)]
    author = await look_up(db, http, make_article)
    assert author == AuthorInfo(
        name="Jane Smith",
        profile_status=ProfileStatus.FOUND,
        summary="Jane Smith is a journalist.",
        profile_url="https://en.wikipedia.org/wiki/Jane_Smith",
        other_articles=[],
    )


@pytest.mark.parametrize(
    "pages",
    [
        pytest.param([], id="no_results"),
        pytest.param([build_page(description="British politician")], id="other_job"),
        pytest.param([build_page(description="American film editor")], id="film_editor"),
        pytest.param([build_page(description=None)], id="no_description"),
        pytest.param([build_page(description="American journalist (1904–1980)")], id="dead"),
        pytest.param([build_page(description="Journalist (died 1980)")], id="dead_unknown_birth"),
        pytest.param([build_page(description="Fictional reporter")], id="fictional"),
        pytest.param([build_page("Jane Smithson")], id="similar_name"),
        pytest.param([build_page(is_disambiguation=True)], id="disambiguation"),
        pytest.param(
            [build_page("Jane Smith (editor)", "Newspaper editor"), build_page()],
            id="two_journalists",
        ),
    ],
)
async def test_unreliable_results_give_no_match(
    pages: list[WikipediaPage],
    fake_wikipedia: FakeWikipedia,
    db: aiosqlite.Connection,
    http: httpx.AsyncClient,
    make_article: ArticleFactory,
) -> None:
    fake_wikipedia.outcome = pages
    author = await look_up(db, http, make_article)
    assert author.profile_status == ProfileStatus.NO_MATCH
    assert (author.summary, author.profile_url) == (None, None)


async def test_journalist_is_found_beside_a_namesake(
    fake_wikipedia: FakeWikipedia,
    db: aiosqlite.Connection,
    http: httpx.AsyncClient,
    make_article: ArticleFactory,
) -> None:
    fake_wikipedia.outcome = [
        build_page(description="British politician"),
        build_page("Jane Smith (reporter)", "Canadian reporter"),
    ]
    assert (await look_up(db, http, make_article)).profile_status == ProfileStatus.FOUND


async def test_wikipedia_failure_still_returns_other_articles(
    fake_wikipedia: FakeWikipedia,
    db: aiosqlite.Connection,
    http: httpx.AsyncClient,
    make_article: ArticleFactory,
) -> None:
    fake_wikipedia.outcome = WikipediaError()
    other_article = make_article(author="Jane Smith")
    await insert_new_articles([other_article], db)
    author = await look_up(db, http, make_article)
    assert author.profile_status == ProfileStatus.UNAVAILABLE
    assert author.other_articles == [other_article]


async def test_other_articles_exclude_current_and_stop_at_five(
    fake_wikipedia: FakeWikipedia,
    db: aiosqlite.Connection,
    http: httpx.AsyncClient,
    make_article: ArticleFactory,
) -> None:
    await insert_new_articles([make_article(author="Jane Smith") for _ in range(7)], db)
    assert len((await look_up(db, http, make_article)).other_articles) == 5


async def test_not_a_person_makes_no_wikipedia_request(
    fake_wikipedia: FakeWikipedia,
    db: aiosqlite.Connection,
    http: httpx.AsyncClient,
    make_article: ArticleFactory,
) -> None:
    other_article = make_article(author="Reuters")
    await insert_new_articles([other_article], db)
    author = await look_up(db, http, make_article, author="Reuters")
    assert (author.name, author.profile_status) == (None, ProfileStatus.NOT_A_PERSON)
    assert author.other_articles == [other_article]
    assert fake_wikipedia.searched_names == []


async def test_missing_author_lists_no_other_articles(
    fake_wikipedia: FakeWikipedia,
    db: aiosqlite.Connection,
    http: httpx.AsyncClient,
    make_article: ArticleFactory,
) -> None:
    await insert_new_articles([make_article(author="")], db)
    author = await look_up(db, http, make_article, author="")
    assert (author.profile_status, author.other_articles) == (ProfileStatus.NOT_A_PERSON, [])


async def test_unknown_article_raises_not_found(
    db: aiosqlite.Connection, http: httpx.AsyncClient
) -> None:
    with pytest.raises(ArticleNotFoundError):
        await get_author_info("missing", "drone-news/1.0", http, db)
