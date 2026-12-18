# defines the domain model for evidence records collected during an investigation
# uses pydantic for runtime validation as evidence is received from external tools

from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


# pydantic model defining the EvidenceRecord contract
class EvidenceRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # Mandatory fields

    # unique identity of the evidence record
    evidence_id: UUID

    # identifies the investigation associated with this evidence
    investigation_id: UUID

    # identifies the tool execution that produced this evidence
    tool_execution_id: UUID

    # identifies the source from which the evidence was collected
    source: str = Field(max_length=128)

    # stores the original evidence payload returned by the source
    payload: dict[str, Any]

    # captures the original observation timestamp, if available
    observed_at: datetime | None = None

    # captures when AIOA collected the evidence
    collected_at: datetime = Field(default_factory=lambda: datetime.now(UTC))

    # define validator for source field | Must not be empty or whitespace-only
    @field_validator("source")
    @classmethod
    def validate_source(cls, value: str) -> str:

        normalized_value = value.strip()

        if not normalized_value:
            raise ValueError("Evidence source can't be empty")
        else:
            return normalized_value

    # define validator for timestamps | Must be timezone-aware and normalized to UTC
    @field_validator("observed_at", "collected_at")
    @classmethod
    def validate_timestamps(
        cls,
        value: datetime | None,
    ) -> datetime | None:

        if value is None:
            return None

        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("Evidence timestamps must be timezone-aware")
        else:
            return value.astimezone(UTC)
