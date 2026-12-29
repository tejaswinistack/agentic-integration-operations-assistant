from datetime import datetime
from uuid import UUID

from pydantic import BaseModel

from aioa.domain.investigation import InvestigationOutcome, InvestigationStatus


class InvestigationListItem(BaseModel):
    investigation_id: UUID
    display_id: str
    incident_description: str
    reference_id: str | None
    source_application: str | None
    status: InvestigationStatus
    outcome: InvestigationOutcome | None
    created_at: datetime
    updated_at: datetime
    finished_at: datetime | None


class InvestigationListResponse(BaseModel):
    items: list[InvestigationListItem]
    total: int
    page: int
    page_size: int
    total_pages: int
