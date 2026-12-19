# defines ORM for evidence records collected during an investigation

from __future__ import annotations

from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any
from uuid import UUID, uuid4

from sqlalchemy import JSON, DateTime, ForeignKey, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from aioa.persistence.models.base import Base
from aioa.persistence.models.hypothesis_evidence import hypothesis_evidence

if TYPE_CHECKING:
    from aioa.persistence.models.hypothesis import Hypothesis
    from aioa.persistence.models.investigation import Investigation
    from aioa.persistence.models.tool_execution import ToolExecution


# define ORM class
class EvidenceRecord(Base):
    __tablename__ = "evidence_records"

    # define python class fields and corresponding table field mapping

    # unique identity of the evidence record
    evidence_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid4,
    )

    # identifies the investigation associated with this evidence
    investigation_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("investigations.investigation_id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    # identifies the tool execution that produced this evidence
    tool_execution_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("tool_executions.tool_execution_id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    # identifies the source from which the evidence was collected
    source: Mapped[str] = mapped_column(
        String(128),
        nullable=False,
    )

    # stores the original evidence payload returned by the source
    payload: Mapped[dict[str, Any]] = mapped_column(
        JSON,
        nullable=False,
    )

    # captures the original observation timestamp, if available
    observed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        default=None,
    )

    # captures when AIOA collected the evidence
    collected_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
    )

    # below are ORM field to ORM field mapping to create relationship between them

    # provides access to the investigation associated with this evidence
    investigation: Mapped[Investigation] = relationship(
        "Investigation",
        back_populates="evidence_records",
    )

    # provides access to the tool execution that produced this evidence
    tool_execution: Mapped[ToolExecution] = relationship(
        "ToolExecution",
        back_populates="evidence_records",
    )

    # provides access to hypotheses associated with this evidence
    hypotheses: Mapped[list[Hypothesis]] = relationship(
        "Hypothesis",
        secondary=hypothesis_evidence,
        back_populates="evidence_records",
        viewonly=True,
    )
