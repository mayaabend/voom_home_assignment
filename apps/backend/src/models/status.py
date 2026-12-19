from datetime import datetime

from pydantic import BaseModel, ConfigDict


class CollectionStatus(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    last_success_at: datetime | None
    is_latest_attempt_failed: bool
    is_sample_mode: bool
