# defines ORM for tool executions performed during an investigation

from __future__ import annotations

from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any
from uuid import UUID, uuid4

from sqlalchemy import JSON, CheckConstraint, DateTime, ForeignKey, Integer, String, Text, Uuid
from sqlalchemy import Enum as SQLAlchemyEnum
from sqlalchemy.orm import Mapped, mapped_column, relationship

from aioa.domain.tool_execution import ToolExecutionStatus
from aioa.persistence.models.base import Base

if TYPE_CHECKING:
    from aioa.persistence.models.evidence import EvidenceRecord
    from aioa.persistence.models.investigation import Investigation


# define ORM class
class ToolExecution(Base):
    __tablename__ = "tool_executions"

    __table_args__ = (
        CheckConstraint(
            "duration_ms IS NULL OR duration_ms >= 0",
            name="ck_tool_executions_duration_non_negative",
        ),
        CheckConstraint(
            "result_count IS NULL OR result_count >= 0",
            name="ck_tool_executions_result_count_non_negative",
        ),
    )

    # define python class fields and corresponding table field mapping

    # identifies the individual tool execution
    tool_execution_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid4,
    )

    # identifies the investigation associated with this execution
    investigation_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("investigations.investigation_id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    # identifies the tool invoked by AIOA
    tool_name: Mapped[str] = mapped_column(
        String(128),
        nullable=False,
    )

    # captures the sanitized parameters passed to the tool
    input_parameters: Mapped[dict[str, Any]] = mapped_column(
        JSON,
        nullable=False,
    )

    # stores the fingerprint of the logical tool request
    request_fingerprint: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        index=True,
    )

    # identifies the previous execution when this is a retry
    retry_of_tool_execution_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("tool_executions.tool_execution_id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )

    # defines the current tool execution lifecycle status
    status: Mapped[ToolExecutionStatus] = mapped_column(
        SQLAlchemyEnum(
            ToolExecutionStatus,
            name="tool_execution_status",
            native_enum=False,
            create_constraint=True,
        ),
        nullable=False,
        default=ToolExecutionStatus.PENDING,
    )

    # captures when the tool execution was requested
    requested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
    )

    # captures when the actual tool execution started
    started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        default=None,
    )

    # captures when the tool execution finished
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        default=None,
    )

    # captures the total execution duration in milliseconds
    duration_ms: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
        default=None,
    )

    # captures the number of evidence records returned by the tool
    result_count: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
        default=None,
    )

    # captures the error code when tool execution fails
    error_code: Mapped[str | None] = mapped_column(
        String(128),
        nullable=True,
        default=None,
    )

    # captures the error message when tool execution fails
    error_message: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
        default=None,
    )

    # below are ORM field to ORM field mapping to create relationship between them

    # provides access to the investigation associated with this execution
    investigation: Mapped[Investigation] = relationship(
        "Investigation",
        back_populates="tool_executions",
    )

    # provides access to all evidence records produced by this execution
    evidence_records: Mapped[list[EvidenceRecord]] = relationship(
        "EvidenceRecord",
        back_populates="tool_execution",
    )
