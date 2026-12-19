from datetime import datetime

from pydantic import BaseModel, ConfigDict


class FetchRun(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str
    finished_at: datetime
    is_successful: bool
    new_article_count: int
    error_code: str | None
