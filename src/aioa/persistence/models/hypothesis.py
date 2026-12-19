# defines the ORM model for investigation hypotheses

from __future__ import annotations

from datetime import UTC, datetime
from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from sqlalchemy import (
    DateTime,
    ForeignKey,
    Text,
    Uuid,
)
from sqlalchemy import Enum as SQLAlchemyEnum
from sqlalchemy.orm import Mapped, mapped_column, relationship

from aioa.domain.hypothesis import (
    HypothesisAssessment,
    HypothesisConfidence,
    HypothesisStatus,
)
from aioa.persistence.models.base import Base
from aioa.persistence.models.hypothesis_evidence import hypothesis_evidence

if TYPE_CHECKING:
    from aioa.persistence.models.evidence import EvidenceRecord
    from aioa.persistence.models.investigation import Investigation


# defines the database mapping for hypotheses
class Hypothesis(Base):
    __tablename__ = "hypotheses"

    # uniquely identifies the hypothesis
    hypothesis_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid4,
    )

    # identifies the investigation associated with this hypothesis
    investigation_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("investigations.investigation_id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    # describes the possible explanation being investigated
    description: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    # captures why this hypothesis is being considered
    rationale: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    # defines the current hypothesis lifecycle status
    status: Mapped[HypothesisStatus] = mapped_column(
        SQLAlchemyEnum(
            HypothesisStatus,
            name="hypothesis_status",
            native_enum=False,
            create_constraint=True,
            values_callable=lambda enum_type: [item.value for item in enum_type],
        ),
        nullable=False,
        default=HypothesisStatus.ACTIVE,
    )

    # captures the evidence-based assessment
    assessment: Mapped[HypothesisAssessment] = mapped_column(
        SQLAlchemyEnum(
            HypothesisAssessment,
            name="hypothesis_assessment",
            native_enum=False,
            create_constraint=True,
            values_callable=lambda enum_type: [item.value for item in enum_type],
        ),
        nullable=False,
        default=HypothesisAssessment.UNASSESSED,
    )

    # captures the qualitative confidence level
    confidence: Mapped[HypothesisConfidence] = mapped_column(
        SQLAlchemyEnum(
            HypothesisConfidence,
            name="hypothesis_confidence",
            native_enum=False,
            create_constraint=True,
            values_callable=lambda enum_type: [item.value for item in enum_type],
        ),
        nullable=False,
        default=HypothesisConfidence.UNKNOWN,
    )

    # captures when the hypothesis was created
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
    )

    # captures when the hypothesis was last updated
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
    )

    # defines the relationship with the parent investigation
    investigation: Mapped[Investigation] = relationship(
        back_populates="hypotheses",
    )

    # provides access to evidence records associated with this hypothesis
    evidence_records: Mapped[list[EvidenceRecord]] = relationship(
        "EvidenceRecord",
        secondary=hypothesis_evidence,
        back_populates="hypotheses",
        viewonly=True,
    )
