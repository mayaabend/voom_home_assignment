import re
from pathlib import Path

import pytest
from pydantic import ValidationError

from src.common.settings import Settings, get_settings


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    for variable_name in Settings.model_fields:
        monkeypatch.delenv(variable_name.upper(), raising=False)


def load_settings() -> Settings:
    return Settings(_env_file=None)  # pyright: ignore[reportCallIssue]


def test_missing_api_key_stops_startup() -> None:
    with pytest.raises(ValidationError, match="NEWS_API_KEY is required"):
        load_settings()


@pytest.mark.parametrize("blank_key", ["", "   "])
def test_blank_api_key_is_treated_as_missing(
    blank_key: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("NEWS_API_KEY", blank_key)
    with pytest.raises(ValidationError, match="NEWS_API_KEY is required"):
        load_settings()


def test_sample_mode_needs_no_api_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SAMPLE_MODE", "true")
    settings = load_settings()
    assert settings.sample_mode
    assert settings.news_api_key is None


def test_interval_below_15_minutes_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NEWS_API_KEY", "secret-key")
    monkeypatch.setenv("FETCH_INTERVAL_MINUTES", "14")
    with pytest.raises(ValidationError, match="fetch_interval_minutes"):
        load_settings()


def test_validation_error_does_not_show_the_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NEWS_API_KEY", "secret-key")
    monkeypatch.setenv("FETCH_INTERVAL_MINUTES", "1")
    with pytest.raises(ValidationError) as error:
        load_settings()
    assert "secret-key" not in str(error.value)
    assert "input_value" not in str(error.value)


def test_documented_defaults_apply(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NEWS_API_KEY", "secret-key")
    settings = load_settings()
    assert settings.fetch_interval_minutes == 60
    assert settings.news_language == "en"
    assert settings.news_query == 'drone OR drones OR UAV OR "unmanned aircraft"'
    # Wikipedia refuses apps that do not say how to contact their owner.
    assert "(https://github.com/mayaabend/voom_home_assignment)" in settings.wikipedia_user_agent


def test_env_example_lists_every_setting_with_its_default(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    env_example = (Path(__file__).parents[4] / ".env.example").read_text()
    uncommented_example = re.sub(r"^# (?=[A-Z_]+=)", "", env_example, flags=re.MULTILINE)
    listed_names = set(re.findall(r"^([A-Z_]+)=", uncommented_example, flags=re.MULTILINE))
    assert listed_names == {name.upper() for name in Settings.model_fields}

    env_file = tmp_path / ".env"
    env_file.write_text(uncommented_example)
    monkeypatch.setenv("NEWS_API_KEY", "secret-key")
    example_settings = Settings(_env_file=env_file)  # pyright: ignore[reportCallIssue]
    assert example_settings == load_settings()


def test_spaces_around_the_api_key_are_removed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NEWS_API_KEY", " secret-key ")
    api_key = load_settings().news_api_key
    assert api_key is not None
    assert api_key.get_secret_value() == "secret-key"


def test_settings_are_loaded_once(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NEWS_API_KEY", "secret-key")
    get_settings.cache_clear()
    try:
        assert get_settings() is get_settings()
    finally:
        get_settings.cache_clear()


@pytest.mark.parametrize(("key", "expected"), [(" claude-key ", "claude-key"), ("   ", None)])
def test_anthropic_key_is_optional(
    key: str, expected: str | None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("NEWS_API_KEY", "secret-key")
    monkeypatch.setenv("ANTHROPIC_API_KEY", key)
    api_key = load_settings().anthropic_api_key
    assert (api_key.get_secret_value() if api_key else None) == expected
