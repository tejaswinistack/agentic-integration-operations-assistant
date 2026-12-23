from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from aioa.domain.investigation import InvestigationStatus


class InvestigationAcknowledgement(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # identifies the business investigation
    investigation_id: UUID

    # identifies the LangGraph execution thread
    thread_id: str = Field(min_length=1, max_length=36)

    # human-friendly investigation reference
    display_id: str = Field(min_length=1, max_length=32)

    # defines the current investigation lifecycle status
    status: InvestigationStatus

    created_at: datetime
