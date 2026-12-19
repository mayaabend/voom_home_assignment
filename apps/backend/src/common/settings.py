from functools import lru_cache
from pathlib import Path
from typing import Literal, Self

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from src.common.constants import (
    DEFAULT_FETCH_INTERVAL_MINUTES,
    DEFAULT_NEWS_LANGUAGE,
    DEFAULT_NEWS_QUERY,
    DEFAULT_WIKIPEDIA_USER_AGENT,
    MIN_FETCH_INTERVAL_MINUTES,
)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        # .env.example lists every variable with no value, so a blank must mean "not set".
        env_ignore_empty=True,
        extra="ignore",
        # Validation errors print their input by default, which would reveal the API key.
        hide_input_in_errors=True,
    )

    news_api_key: SecretStr | None = None
    news_query: str = DEFAULT_NEWS_QUERY
    news_language: str = DEFAULT_NEWS_LANGUAGE
    fetch_interval_minutes: int = Field(
        default=DEFAULT_FETCH_INTERVAL_MINUTES, ge=MIN_FETCH_INTERVAL_MINUTES
    )
    database_path: Path = Path("data/news.db")
    web_dist_path: Path = Path("apps/web/dist")
    anthropic_api_key: SecretStr | None = None
    wikipedia_user_agent: str = DEFAULT_WIKIPEDIA_USER_AGENT
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    sample_mode: bool = False

    @field_validator("news_api_key", "anthropic_api_key", mode="before")
    @classmethod
    def treat_blank_key_as_missing(cls, api_key: object) -> object:
        return (api_key.strip() or None) if isinstance(api_key, str) else api_key

    @model_validator(mode="after")
    def require_api_key_unless_sample_mode(self) -> Self:
        if self.news_api_key is None and not self.sample_mode:
            raise ValueError("NEWS_API_KEY is required unless SAMPLE_MODE is true")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
