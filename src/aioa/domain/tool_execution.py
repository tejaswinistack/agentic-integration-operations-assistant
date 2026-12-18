# defines the domain model for tool execution and its lifecycle status

from datetime import UTC, datetime
from enum import StrEnum
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


# define tool execution lifecycle statuses
class ToolExecutionStatus(StrEnum):
    PENDING = "PENDING"
    RUNNING = "RUNNING"
    SUCCEEDED = "SUCCEEDED"
    FAILED = "FAILED"
    TIMED_OUT = "TIMED_OUT"
    BLOCKED = "BLOCKED"
    CANCELLED = "CANCELLED"


# pydantic model defining the ToolExecution contract
class ToolExecution(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # Mandatory fields

    # unique identity of the tool execution
    tool_execution_id: UUID

    # identifies the investigation associated with this execution
    investigation_id: UUID

    # name of the tool invoked by AIOA
    tool_name: str = Field(min_length=1, max_length=128)

    # sanitized parameters passed to the tool
    input_parameters: dict[str, Any]

    # fingerprint of the tool request for duplicate detection
    request_fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")

    # Optional fields

    # identifies the previous execution if this is a retry
    retry_of_tool_execution_id: UUID | None = None

    # defines the current execution lifecycle status
    status: ToolExecutionStatus = ToolExecutionStatus.PENDING

    # captures when the tool execution was requested
    requested_at: datetime = Field(default_factory=lambda: datetime.now(UTC))

    # captures when the actual tool execution started
    started_at: datetime | None = None

    # captures when the tool execution finished
    completed_at: datetime | None = None

    # captures the total execution duration in milliseconds
    duration_ms: int | None = Field(default=None, ge=0)

    # captures the number of evidence records returned by the tool
    result_count: int | None = Field(default=None, ge=0)

    # captures the error code when tool execution fails
    error_code: str | None = Field(default=None, max_length=128)

    # captures the error message when tool execution fails
    error_message: str | None = None

    # define validator for tool_name | Must not be empty or whitespace-only
    @field_validator("tool_name")
    @classmethod
    def validate_tool_name(cls, value: str) -> str:

        normalized_value = value.strip()

        if not normalized_value:
            raise ValueError("Tool name can't be empty")
        else:
            return normalized_value

    # define validator for timestamps | Must be timezone-aware and normalized to UTC
    @field_validator("requested_at", "started_at", "completed_at")
    @classmethod
    def validate_timestamps(
        cls,
        value: datetime | None,
    ) -> datetime | None:

        if value is None:
            return None

        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("Tool execution timestamps must be timezone-aware")
        else:
            return value.astimezone(UTC)
