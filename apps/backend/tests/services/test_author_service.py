from collections.abc import AsyncIterator

import aiosqlite
import httpx
import pytest
from anthropic import AsyncAnthropic

from src.clients import claude, wikipedia
from src.clients.claude import AuthorAnswer
from src.clients.wikipedia import WikipediaPage
from src.common.errors import ArticleNotFoundError, AuthorSearchError, WikipediaError
from src.models.author import AuthorInfo, ProfileSource, ProfileStatus, WebProfile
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


class FakeClaude:
    def __init__(self) -> None:
        self.outcome: WebProfile | Exception | None = None
        self.searches: list[tuple[str, str]] = []

    async def search(self, name: str, publisher: str, *_: object) -> AuthorAnswer:
        self.searches.append((name, publisher))
        if isinstance(self.outcome, Exception):
            raise self.outcome
        return AuthorAnswer(
            profile=self.outcome, input_tokens=900, output_tokens=80, search_count=1
        )


@pytest.fixture
def fake_claude(monkeypatch: pytest.MonkeyPatch) -> FakeClaude:
    fake = FakeClaude()
    monkeypatch.setattr(claude, "find_author_profile", fake.search)
    return fake


@pytest.fixture
def anthropic_client() -> AsyncAnthropic:
    return AsyncAnthropic(api_key="secret-key")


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
    anthropic_client: AsyncAnthropic | None = None,
) -> AuthorInfo:
    article = make_article(author=author)
    await insert_new_articles([article], db)
    return await get_author_info(article.id, "drone-news/1.0", http, anthropic_client, db)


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
        profile_source=ProfileSource.WIKIPEDIA,
        summary="Jane Smith is a journalist.",
        source_urls=["https://en.wikipedia.org/wiki/Jane_Smith"],
        stored_article_count=1,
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
    assert (author.profile_source, author.summary, author.source_urls) == (None, None, [])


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
    author = await look_up(db, http, make_article)
    assert len(author.other_articles) == 5
    assert author.stored_article_count == 8


async def test_not_a_person_is_never_looked_up(
    fake_wikipedia: FakeWikipedia,
    fake_claude: FakeClaude,
    anthropic_client: AsyncAnthropic,
    db: aiosqlite.Connection,
    http: httpx.AsyncClient,
    make_article: ArticleFactory,
) -> None:
    other_article = make_article(author="Reuters")
    await insert_new_articles([other_article], db)
    author = await look_up(db, http, make_article, "Reuters", anthropic_client)
    assert (author.name, author.profile_status) == (None, ProfileStatus.NOT_A_PERSON)
    assert author.other_articles == [other_article]
    assert fake_wikipedia.searched_names == []
    assert fake_claude.searches == []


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
        await get_author_info("missing", "drone-news/1.0", http, None, db)


WEB_PROFILE = WebProfile(
    summary="Jane Smith covers aviation.", source_urls=["https://example.com/jane"]
)


@pytest.mark.parametrize("wikipedia_outcome", [[], WikipediaError()])
async def test_web_is_searched_when_wikipedia_has_no_answer(
    wikipedia_outcome: list[WikipediaPage] | Exception,
    fake_wikipedia: FakeWikipedia,
    fake_claude: FakeClaude,
    anthropic_client: AsyncAnthropic,
    db: aiosqlite.Connection,
    http: httpx.AsyncClient,
    make_article: ArticleFactory,
) -> None:
    fake_wikipedia.outcome = wikipedia_outcome
    fake_claude.outcome = WEB_PROFILE
    author = await look_up(db, http, make_article, "By Jane Smith", anthropic_client)
    assert author.profile_status == ProfileStatus.FOUND
    assert author.profile_source == ProfileSource.WEB_SEARCH
    assert (author.summary, author.source_urls) == (WEB_PROFILE.summary, WEB_PROFILE.source_urls)
    assert fake_claude.searches == [("Jane Smith", "Example News")]


async def test_wikipedia_match_needs_no_paid_search(
    fake_wikipedia: FakeWikipedia,
    fake_claude: FakeClaude,
    anthropic_client: AsyncAnthropic,
    db: aiosqlite.Connection,
    http: httpx.AsyncClient,
    make_article: ArticleFactory,
) -> None:
    fake_wikipedia.outcome = [build_page()]
    author = await look_up(db, http, make_article, "Jane Smith", anthropic_client)
    assert author.profile_source == ProfileSource.WIKIPEDIA
    assert fake_claude.searches == []


async def test_without_a_key_the_web_is_not_searched(
    fake_wikipedia: FakeWikipedia,
    fake_claude: FakeClaude,
    db: aiosqlite.Connection,
    http: httpx.AsyncClient,
    make_article: ArticleFactory,
) -> None:
    author = await look_up(db, http, make_article)
    assert author.profile_status == ProfileStatus.NO_MATCH
    assert fake_claude.searches == []


@pytest.mark.parametrize(
    ("outcome", "expected_status"),
    [(WEB_PROFILE, ProfileStatus.FOUND), (None, ProfileStatus.NO_MATCH)],
)
async def test_each_author_is_searched_only_once(
    outcome: WebProfile | None,
    expected_status: ProfileStatus,
    fake_wikipedia: FakeWikipedia,
    fake_claude: FakeClaude,
    anthropic_client: AsyncAnthropic,
    db: aiosqlite.Connection,
    http: httpx.AsyncClient,
    make_article: ArticleFactory,
) -> None:
    fake_claude.outcome = outcome
    first = await look_up(db, http, make_article, "Jane Smith", anthropic_client)
    second = await look_up(db, http, make_article, "Jane Smith", anthropic_client)
    assert first.profile_status == second.profile_status == expected_status
    assert first.summary == second.summary
    assert len(fake_claude.searches) == 1


async def test_failed_search_is_unavailable_and_can_be_retried(
    fake_wikipedia: FakeWikipedia,
    fake_claude: FakeClaude,
    anthropic_client: AsyncAnthropic,
    db: aiosqlite.Connection,
    http: httpx.AsyncClient,
    make_article: ArticleFactory,
) -> None:
    fake_claude.outcome = AuthorSearchError()
    author = await look_up(db, http, make_article, "Jane Smith", anthropic_client)
    assert author.profile_status == ProfileStatus.UNAVAILABLE
    fake_claude.outcome = WEB_PROFILE
    author = await look_up(db, http, make_article, "Jane Smith", anthropic_client)
    assert author.profile_status == ProfileStatus.FOUND
