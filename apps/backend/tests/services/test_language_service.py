import pytest

from src.services.language_service import is_english


@pytest.mark.parametrize(
    ("title", "description"),
    [
        ("Drones hunt down liquor dens hidden in Keonjhar forests", None),
        # Detection alone takes this headline for another language.
        ("Navy retires its oldest surveillance drones", None),
        ("Drone crash", None),
        (
            "Oil slips but Middle East tanker attacks reboot risk premium",
            "Oil prices eased Friday but stayed on course for weekly gains.",
        ),
        (
            "Nicușor Dan: Russia attacked three ships",
            "The Romanian president blamed Russia for drone strikes on ships in the Black Sea.",
        ),
        ("2026", "1 2 3 4 5 6 7 8 9 " * 5),
    ],
)
def test_english_article_is_accepted(title: str, description: str | None) -> None:
    assert is_english(title, description)


@pytest.mark.parametrize(
    ("title", "description"),
    [
        pytest.param(
            "Nicușor Dan afirmă că navele comerciale lovite vineri în Marea Neagră au fost atacate",
            "Președintele Nicușor Dan a făcut declarații după un briefing de securitate.",
            id="romanian",
        ),
        pytest.param(
            "No title",
            "Atacurile cu drone rusești asupra navelor comerciale din apele teritoriale.",
            id="english_placeholder_title",
        ),
        pytest.param(
            "【12月19日】看軍聞學英語",
            "Army AH-64 Apache attack helicopters destroyed three target drones in Germany.",
            id="chinese_title_with_english_description",
        ),
        pytest.param("Дроны атаковали порт", None, id="short_russian_title"),
    ],
)
def test_article_in_another_language_is_rejected(title: str, description: str | None) -> None:
    assert not is_english(title, description)
