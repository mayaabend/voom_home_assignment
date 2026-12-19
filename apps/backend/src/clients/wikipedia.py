from time import perf_counter

import httpx
from pydantic import BaseModel, ConfigDict, Field

from src.common.errors import WikipediaError
from src.common.logger import get_logger
from src.common.timing import elapsed_ms

WIKIPEDIA_API_URL = "https://en.wikipedia.org/w/api.php"
# The most Wikipedia allows with summaries. Fewer could miss a second person of the same name.
MAX_PAGES = 20
SUMMARY_SENTENCES = 2
TIMEOUT_SECONDS = 5

logger = get_logger(__name__)


class WikipediaPage(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True, populate_by_name=True)

    title: str
    description: str | None = None
    summary: str = Field(default="", validation_alias="extract")
    url: str = Field(validation_alias="fullurl")
    is_disambiguation: bool = False


async def search_pages(name: str, user_agent: str, http: httpx.AsyncClient) -> list[WikipediaPage]:
    started_at = perf_counter()
    try:
        response = await http.get(
            WIKIPEDIA_API_URL,
            params={
                "action": "query",
                "format": "json",
                "formatversion": 2,
                "generator": "search",
                "gsrsearch": name,
                "gsrlimit": MAX_PAGES,
                "prop": "extracts|description|info|pageprops",
                "exintro": 1,
                "explaintext": 1,
                "exsentences": SUMMARY_SENTENCES,
                "exlimit": MAX_PAGES,
                "inprop": "url",
                "ppprop": "disambiguation",
            },
            headers={"User-Agent": user_agent},
            timeout=TIMEOUT_SECONDS,
        )
        response.raise_for_status()
        pages = _parse_pages(response)
    except (httpx.HTTPError, ValueError) as error:
        failure = WikipediaError()
        logger.warning(
            "wikipedia.request_failed",
            error_code=failure.code,
            status_code=(
                error.response.status_code if isinstance(error, httpx.HTTPStatusError) else None
            ),
            duration_ms=elapsed_ms(started_at),
        )
        raise failure from error
    logger.info(
        "wikipedia.request_completed",
        status_code=response.status_code,
        duration_ms=elapsed_ms(started_at),
    )
    return pages


def _parse_pages(response: httpx.Response) -> list[WikipediaPage]:
    """Raise ValueError (which includes ValidationError) when the answer is not usable."""
    body = response.json()
    if not isinstance(body, dict) or "error" in body:
        raise ValueError("unexpected response")
    # Wikipedia leaves "query" out when nothing matches.
    query = body.get("query", {})
    raw_pages = query.get("pages", []) if isinstance(query, dict) else None
    if not isinstance(raw_pages, list) or not all(isinstance(page, dict) for page in raw_pages):
        raise ValueError("unexpected response")
    return [
        WikipediaPage.model_validate(
            # The page property is present but empty, so its value says nothing.
            raw_page | {"is_disambiguation": "disambiguation" in raw_page.get("pageprops", {})}
        )
        for raw_page in raw_pages
    ]
