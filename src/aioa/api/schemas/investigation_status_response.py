from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from aioa.domain.investigation import InvestigationStatus


class InvestigationStatusResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    investigation_id: UUID
    display_id: str
    status: InvestigationStatus
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    updated_at: datetime
    last_failure_reason: str | None
