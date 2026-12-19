"""Compare Claude models on the author web search. Costs about $2.60 on every run.

Run with `make evaluate-authors`.
"""

import asyncio

from anthropic import AsyncAnthropic
from pydantic import BaseModel, ConfigDict

from src.clients.claude import AuthorAnswer, find_author_profile
from src.common.errors import AuthorSearchError
from src.common.settings import get_settings

# US dollars per million input and output tokens.
MODEL_PRICES = {"claude-opus-5-5": (4.0, 20.0), "claude-sonnet-5-5": (2.0, 10.0)}
PRICE_PER_SEARCH = 0.01


class AuthorCase(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    name: str
    publisher: str
    is_real_pair: bool


REAL_BYLINES = (
    ("Yudhvir Rana", "The Times of India"),
    ("Hemali Chhapia", "The Times of India"),
    ("Ahamed Ali", "The Times of India"),
    ("Glenn Zorpette", "Ieee.org"),
    ("Tyler Durden", "Zerohedge.com"),
    ("Joseph Chen", "Digitimes"),
    ("Kyle Matthews", "Yahoo Entertainment"),
    ("Demi Williams", "TechRadar"),
    ("Pete Cuddihy", "Fox News"),
    ("Steph Rodriguez", "KQED"),
    ("Alex Cooke", "Fstoppers"),
    ("Choong-Koo Lee", "War on the Rocks"),
)
# Real authors paired with a publisher they are not known to write for, so any profile is wrong.
MISMATCHED_BYLINES = (
    ("Glenn Zorpette", "KQED"),
    ("Alex Cooke", "Digitimes"),
    ("Steph Rodriguez", "Haaretz"),
    ("Hagai Amit", "Fstoppers"),
    ("Liz Spikol", "The Times of India"),
    ("Jourdan Aldredge", "Human Rights Watch"),
)
CASES = [
    AuthorCase(name=name, publisher=publisher, is_real_pair=is_real_pair)
    for bylines, is_real_pair in ((REAL_BYLINES, True), (MISMATCHED_BYLINES, False))
    for name, publisher in bylines
]


def calculate_cost(model: str, input_tokens: int, output_tokens: int, search_count: int) -> float:
    input_price, output_price = MODEL_PRICES[model]
    token_cost = (input_tokens * input_price + output_tokens * output_price) / 1_000_000
    return token_cost + search_count * PRICE_PER_SEARCH


async def evaluate_model(model: str, cases: list[AuthorCase], client: AsyncAnthropic) -> str:
    # One search at a time, to stay below the API's rate limits.
    outcomes = [(case, await _search(case, model, client)) for case in cases]
    return _build_report(model, outcomes)


async def _search(case: AuthorCase, model: str, client: AsyncAnthropic) -> AuthorAnswer | None:
    """Return None when the search failed. The client has logged why."""
    try:
        return await find_author_profile(case.name, case.publisher, model, client)
    except AuthorSearchError:
        return None


def _build_report(model: str, outcomes: list[tuple[AuthorCase, AuthorAnswer | None]]) -> str:
    answers = [answer for _, answer in outcomes if answer is not None]
    cost = calculate_cost(
        model,
        sum(answer.input_tokens for answer in answers),
        sum(answer.output_tokens for answer in answers),
        sum(answer.search_count for answer in answers),
    )
    lines = [
        f"\n{model}",
        f"  wrong matches on mismatched pairs: {_count_profiles(outcomes, is_real_pair=False)}",
        f"  real authors found, to check by hand: {_count_profiles(outcomes, is_real_pair=True)}",
        f"  failed searches: {len(outcomes) - len(answers)}",
        f"  cost, without failed searches: ${cost:.2f}",
    ]
    for is_real_pair, heading in ((True, "real bylines"), (False, "mismatched pairs")):
        lines.append(f"  {heading}")
        for case, answer in outcomes:
            if case.is_real_pair == is_real_pair:
                lines.extend(_describe_outcome(case, answer))
    return "\n".join(lines)


def _count_profiles(
    outcomes: list[tuple[AuthorCase, AuthorAnswer | None]], *, is_real_pair: bool
) -> str:
    answers = [answer for case, answer in outcomes if case.is_real_pair == is_real_pair]
    found_count = sum(answer is not None and answer.profile is not None for answer in answers)
    return f"{found_count} of {len(answers)}"


def _describe_outcome(case: AuthorCase, answer: AuthorAnswer | None) -> list[str]:
    author = f"    - {case.name}, {case.publisher}"
    if answer is None:
        return [f"{author}: search failed"]
    if answer.profile is None:
        return [f"{author}: nobody found"]
    return [
        f"{author}: {answer.profile.summary}",
        *(f"        {url}" for url in answer.profile.source_urls),
    ]


async def main() -> None:
    api_key = get_settings().anthropic_api_key
    if api_key is None:
        raise SystemExit("Needs ANTHROPIC_API_KEY")
    async with AsyncAnthropic(api_key=api_key.get_secret_value()) as client:
        reports = await asyncio.gather(
            *(evaluate_model(model, CASES, client) for model in MODEL_PRICES)
        )
    print("\n".join(reports))


if __name__ == "__main__":
    asyncio.run(main())
