# Defines the Investigation request contract, lifecycle status, outcome definitions

from datetime import UTC, datetime
from enum import StrEnum
from typing import Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from aioa.domain.incident import IncidentContext


class InvestigationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # Mandatory field
    error_details: str

    # Optional fields
    source_application: str | None = None
    reference_id: str | None = None
    api_name: str | None = None
    api_endpoint: str | None = None

    # define validator for error_details field | Must not be empty or whitespace-only
    @field_validator("error_details")
    @classmethod
    def validate_error_details(cls, value: str) -> str:

        if not value.strip():
            raise ValueError("Error details can't be empty")
        else:
            return value  # retain the original version without striping

    # define validator for optional fields | Trim surrounding whitespace and if empty becomes None
    @field_validator("source_application", "reference_id", "api_name", "api_endpoint")
    @classmethod
    def validate_optional_fields(cls, value: str | None) -> str | None:

        if value is None:
            return None

        normalized_value = value.strip()

        if normalized_value == "":
            return None
        else:
            return normalized_value


class InvestigationStatus(StrEnum):
    CREATED = "CREATED"
    IN_PROGRESS = "IN_PROGRESS"
    PAUSED = "PAUSED"
    WAITING_FOR_APPROVAL = "WAITING_FOR_APPROVAL"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


class InvestigationOutcome(StrEnum):
    ROOT_CAUSE_IDENTIFIED = "ROOT_CAUSE_IDENTIFIED"
    PARTIAL_FINDINGS = "PARTIAL_FINDINGS"
    INCONCLUSIVE = "INCONCLUSIVE"


# pydantic model defining the complete investigation domain entity
class Investigation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # identifies the business investigation
    investigation_id: UUID

    # identifies the LangGraph execution thread
    thread_id: str = Field(min_length=1, max_length=36)

    # human-friendly investigation reference
    display_id: str = Field(min_length=1, max_length=32)

    # defines the current investigation lifecycle status
    status: InvestigationStatus = InvestigationStatus.CREATED

    # captures the investigation result
    outcome: InvestigationOutcome | None = None

    # captures investigation lifecycle timestamps
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    started_at: datetime | None = None
    finished_at: datetime | None = None
    updated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))

    # captures investigation recovery information
    recovery_attempt_count: int = Field(default=0, ge=0)
    max_recovery_attempts: int = Field(ge=0)
    last_failure_reason: str | None = None
    last_recovery_at: datetime | None = None

    # stores the structured incident context
    incident_context: IncidentContext

    # validates the recovery attempt limit
    @model_validator(mode="after")
    def validate_recovery_limit(self) -> Self:
        if self.recovery_attempt_count > self.max_recovery_attempts:
            raise ValueError("Recovery attempt count cannot exceed maximum recovery attempts")
        return self

    # validates identifiers
    @field_validator("thread_id", "display_id")
    @classmethod
    def validate_identifiers(cls, value: str) -> str:
        normalized_value = value.strip()
        if not normalized_value:
            raise ValueError("Investigation identifiers can't be empty")
        return normalized_value

    # validates timestamps and normalizes them to UTC
    @field_validator(
        "created_at",
        "started_at",
        "finished_at",
        "updated_at",
        "last_recovery_at",
    )
    @classmethod
    def validate_timestamps(cls, value: datetime | None) -> datetime | None:
        if value is None:
            return None

        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("Investigation timestamps must be timezone-aware")

        return value.astimezone(UTC)
