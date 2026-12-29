# defines ORM for investigation inclusive of incident_context

from __future__ import annotations

from datetime import UTC, datetime
from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from sqlalchemy import (
    JSON,
    CheckConstraint,
    DateTime,
    Integer,
    String,
    Text,
    Uuid,
)
from sqlalchemy import Enum as SQLAlchemyEnum
from sqlalchemy.orm import Mapped, mapped_column, relationship

from aioa.domain.incident import IncidentContext
from aioa.domain.investigation import InvestigationOutcome, InvestigationStatus
from aioa.persistence.models.base import Base

if TYPE_CHECKING:
    from aioa.persistence.models.evidence import EvidenceRecord
    from aioa.persistence.models.hypothesis import Hypothesis
    from aioa.persistence.models.tool_execution import ToolExecution


# define ORM class
class Investigation(Base):
    __tablename__ = "investigations"

    __table_args__ = (
        CheckConstraint(
            """
            recovery_attempt_count >= 0
            AND max_recovery_attempts >= 0
            AND recovery_attempt_count <= max_recovery_attempts
            """,
            name="ck_investigations_recovery_counts",
        ),
    )

    # define python class fields and corresponding table field mapping

    # Identifies the business investigation throughout its lifecycle.
    investigation_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid4,
    )

    # Identifies the LangGraph execution thread, allowing it to find
    # and resume its checkpointed state.
    thread_id: Mapped[str] = mapped_column(
        String(36),
        unique=True,
        nullable=False,
    )

    # unique human-friendly display id for UI
    display_id: Mapped[str] = mapped_column(
        String(32),
        unique=True,
        nullable=False,
    )

    # define investigation lifecycle status field
    status: Mapped[InvestigationStatus] = mapped_column(
        SQLAlchemyEnum(
            InvestigationStatus,
            name="investigation_status",
            native_enum=False,
            create_constraint=True,
        ),
        nullable=False,
        default=InvestigationStatus.CREATED,
    )

    # define possible investigation result/outcome field
    outcome: Mapped[InvestigationOutcome | None] = mapped_column(
        SQLAlchemyEnum(
            InvestigationOutcome,
            name="investigation_outcome",
            native_enum=False,
            create_constraint=True,
        ),
        nullable=True,
        default=None,
    )

    # final investigation findings
    final_findings: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
        default=None,
    )

    # define field to investigation record creation time
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
    )

    # define field for actual langgraph investigation start time
    started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        default=None,
    )

    # defines field for when the investigation finishes
    finished_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        default=None,
    )

    # define field to track number of investigation recoveries made
    recovery_attempt_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
    )

    # define field to capture max recovery limit for each investigation
    max_recovery_attempts: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    # define field to maintain most recent failure reason
    last_failure_reason: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
        default=None,
    )

    # field to define when the last recovery was made
    last_recovery_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        default=None,
    )

    # Stores the latest canonical incident context snapshot.
    incident_context: Mapped[IncidentContext] = mapped_column(
        JSON,
        nullable=False,
    )

    # define field to track when the investigation record in db got updated
    # this is not related to actual investigation timelines
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
    )

    # below are ORM field to ORM field mapping to create relationships

    # provides access to all evidence records collected for this investigation
    evidence_records: Mapped[list[EvidenceRecord]] = relationship(
        "EvidenceRecord",
        back_populates="investigation",
        passive_deletes="all",
    )

    # provides access to all tool executions performed for this investigation
    tool_executions: Mapped[list[ToolExecution]] = relationship(
        "ToolExecution",
        back_populates="investigation",
        passive_deletes="all",
    )

    # defines the relationship with investigation hypotheses
    hypotheses: Mapped[list[Hypothesis]] = relationship(
        back_populates="investigation",
        passive_deletes="all",
    )
