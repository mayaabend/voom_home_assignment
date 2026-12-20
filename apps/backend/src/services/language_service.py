import unicodedata

from langdetect import DetectorFactory, LangDetectException, detect_langs

ENGLISH = "en"
# Detection took some real English headlines for other languages when it read them alone. From this
# length up, it made no mistakes on 189 English articles.
MIN_DETECTABLE_LENGTH = 80
MIN_CONFIDENCE = 0.9

# Without a fixed seed, the same text can get a different answer each time.
DetectorFactory.seed = 0


def is_english(title: str, description: str | None) -> bool:
    """Reject only text that is clearly not English, because News API is usually right."""
    if not _is_mostly_latin(title):
        return False
    text = f"{title}\n{description or ''}".strip()
    if len(text) < MIN_DETECTABLE_LENGTH:
        return True
    try:
        likeliest = detect_langs(text)[0]
    except LangDetectException:
        # Raised for text without words, such as only numbers.
        return True
    return likeliest.lang == ENGLISH or likeliest.prob < MIN_CONFIDENCE


def _is_mostly_latin(text: str) -> bool:
    letters = [character for character in text if character.isalpha()]
    latin_count = sum("LATIN" in unicodedata.name(letter, "") for letter in letters)
    return latin_count * 2 >= len(letters)
